"""Adapters turn real tool output formats into findings. The payloads below follow what each tool returned when run."""
import pytest
from conftest import SAMPLES

from tutusec.config import get_settings
from tutusec.engines.api_spec import ApiSpecReview
from tutusec.engines.base import Cancelled, Context, EngineError, run_tool
from tutusec.engines.config_review import ConfigReview
from tutusec.engines.osv import OSVScanner
from tutusec.engines.registry import ENGINES, plan
from tutusec.engines.runner_client import MobSF, Schemathesis, Zap
from tutusec.engines.semgrep import Semgrep


def ctx(tmp_path, files, **detection):
    for name, text in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return Context(detection={"kind": "source", "site_root": None, "api_specs": [], "lockfiles": []} | detection, workdir=tmp_path)


def rules(result):
    return {f.rule_id for f in result.findings}


def test_plan_follows_kind_and_categories():
    assert {e for e, _ in plan(["security"], "android")} == {"mobsf"}
    assert {e for e, _ in plan(["dependencies"], "source")} == {"osv"}
    assert "mobsf" not in {e for e, _ in plan(["security", "source"], "source")}


def test_engines_are_unavailable_when_not_configured():
    for e in ("zap", "mobsf", "playwright", "axe", "schemathesis"):
        ok, info = ENGINES[e].probe()
        assert ok is False and info


def test_semgrep_result(tmp_path):
    (tmp_path / "a.js").write_text("line1\nconst apiSecret = 'supersecretvalue';\n")
    data = {"results": [{"check_id": "x.tutusec-js-secret", "path": str(tmp_path / "a.js"), "start": {"line": 2}, "end": {"line": 2},
                         "extra": {"severity": "ERROR", "message": "m", "metadata": {"cwe": ["CWE-798: Hard-coded"], "confidence": "LOW"}}}],
            "paths": {"scanned": ["a.js"]}, "errors": [{"path": str(tmp_path / "b.js"), "level": "warn"}]}
    r = Semgrep().parse(data, tmp_path)
    f = r.findings[0]
    assert (f.severity, f.classification, f.line, f.location) == ("high", "unverified", 2, "a.js")
    assert "supersecretvalue" not in f.evidence and r.partial and r.uncovered_paths == {"b.js"}


def test_semgrep_failure_is_not_a_clean_result():
    with pytest.raises(EngineError):
        Semgrep().parse({"results": [], "errors": [{"level": "error", "message": "bad rule"}], "paths": {"scanned": []}}, None)


def test_osv_result():
    data = {"results": [{"source": {"path": "package-lock.json"}, "packages": [{
        "package": {"name": "lodash", "version": "4.17.15", "ecosystem": "npm"},
        "groups": [{"ids": ["GHSA-x"], "aliases": ["GHSA-x", "CVE-2021-23337"], "max_severity": "7.2"}],
        "vulnerabilities": [{"id": "GHSA-x", "summary": "Command Injection", "affected": [{"package": {"name": "lodash"}, "ranges": [{"type": "SEMVER", "events": [{"introduced": "0"}, {"fixed": "4.17.21"}]}]}]}]}]}]}
    f = OSVScanner().parse(data, None).findings[0]
    assert f.rule_id == "CVE-2021-23337" and f.severity == "high" and f.classification == "confirmed" and "4.17.21" in f.remediation
    assert "was not tested" in f.evidence, "reachability must not be claimed"


def alert(**kw):
    return {"pluginId": "40012", "alertRef": "40012", "alert": "Cross Site Scripting (Reflected)", "risk": "High", "confidence": "Medium", "method": "GET", "param": "q",
            "url": "http://t:9000/search?q=1", "attack": "<script>", "evidence": "<script>", "other": "", "cweid": "79", "description": "d", "solution": "s", "reference": "https://a.example"} | kw


def test_zap_result():
    z = Zap()
    items = [alert(), alert(url="http://t:9000/search?q=2"), alert(pluginId="10038", alertRef="10038-1", alert="CSP not set", risk="Medium", confidence="High", param="", attack="")]
    r = z.parse(items, "http://t:9000", upload=False, active=True)
    assert [(f.severity, f.classification) for f in r.findings] == [("high", "potential"), ("medium", "confirmed")]
    assert r.covers == {"zap:passive:http://t:9000", "zap:active:http://t:9000"}
    up = z.parse(items, "http://t:9000", upload=True, active=False)
    assert len(up.findings) == 1 and up.covers == {"zap:passive:upload"}, "headers of our own test server are not the application's fault"


JUNIT = """<testsuites><testsuite><testcase name="GET /a"><failure>1. Test Case ID: x1

- ST401 API accepts requests without authentication

[200] OK
Reproduce with: curl -X GET http://t/a</failure></testcase><testcase name="GET /b"/></testsuite></testsuites>"""


def test_schemathesis_result():
    data = {"junit": JUNIT, "summary": {"operations": {"tested": 2, "total": 3}, "test_cases": {"generated": 40}}}
    r = Schemathesis().parse(data, writes=False)
    assert len(r.findings) == 1 and r.findings[0].location == "GET /a" and r.findings[0].classification == "confirmed"
    assert [q.status for q in r.qa] == ["passed"] and "not tested" in r.caveat and r.covers == {"schemathesis:read"}
    with pytest.raises(EngineError):
        Schemathesis().parse({"junit": "", "summary": {}})


def test_mobsf_result():
    r = MobSF().parse({"package_name": "com.example.app", "version": "4", "appsec": {
        "high": [{"section": "certificate", "title": "Debug certificate", "description": "Signed with a <b>debug</b> key"}], "warning": [{"section": "code", "title": "Uses weak hash", "description": "Uses weak hash"}], "secure": [{"title": "ok"}]},
        "code_analysis": {"findings": {"android_md5": {"files": {"com/a.java": "12,14"}, "metadata": {"description": "Uses weak hash", "cwe": "CWE-327: Broken", "ref": "https://r.example"}}}}})
    assert [(f.severity, f.location, f.line) for f in r.findings] == [("high", "certificate (com.example.app)", None), ("medium", "com/a.java", 12)]


def test_config_review(tmp_path):
    r = ConfigReview().run(ctx(tmp_path, {
        ".env": "STRIPE_SECRET_KEY=" + "sk_live_" + "4242424242424242abcd", "Dockerfile": "FROM node:latest\nCMD node .", "supabase/migrations/1.sql": "create table public.customers (id int);",
        "firestore.rules": "service cloud.firestore { match /{d=**} { allow read, write: if true; } }", "src/ok.js": "const key = process.env.API_KEY"}))
    text = " ".join(f"{f.title} {f.evidence}" for f in r.findings)
    assert "4242424242" not in text and any("customers" in f.title for f in r.findings)
    assert {f.location for f in r.findings} >= {".env", "Dockerfile", "firestore.rules"} and "src/ok.js" not in {f.location for f in r.findings}


def test_api_spec_review(tmp_path):
    spec = (SAMPLES / "demo-shop/openapi.yaml").read_text()
    assert ApiSpecReview().run(ctx(tmp_path, {"openapi.yaml": spec}, api_specs=["openapi.yaml"])).findings


def test_tool_limits(tmp_path):
    c = Context(detection={}, workdir=tmp_path)
    with pytest.raises(EngineError, match="1 second limit"):
        run_tool(["sleep", "30"], c, 1)
    with pytest.raises(EngineError):
        run_tool(["no-such-scanner"], c, 5)
    c.cancelled = lambda: True
    with pytest.raises(Cancelled):
        run_tool(["sleep", "30"], c, 20)


def test_osv_unreachable_is_plain_and_not_a_clean_result(tmp_path, monkeypatch):
    fake = tmp_path / "osv"
    fake.write_text("#!/bin/sh\necho 'Post https://api.osv.dev/v1/querybatch: no such host' >&2\nexit 127\n")
    fake.chmod(0o755)
    s = get_settings()
    monkeypatch.setattr(s, "osv_bin", str(fake))
    monkeypatch.setattr(s, "osv_offline", False)
    with pytest.raises(EngineError, match="could not reach osv.dev"):
        OSVScanner().run(ctx(tmp_path / "w", {"package-lock.json": "{}"}, lockfiles=["package-lock.json"]))


def test_osv_first_offline_download_failure_is_plain(tmp_path, monkeypatch):
    fake = tmp_path / "osv"
    fake.write_text("#!/bin/sh\necho 'Scanning dir .' >&2\necho 'could not download database' >&2\nexit 127\n")
    fake.chmod(0o755)
    s = get_settings()
    monkeypatch.setattr(s, "osv_bin", str(fake))
    monkeypatch.setattr(s, "osv_offline", True)
    monkeypatch.setattr(s, "osv_db_dir", tmp_path / "db")
    with pytest.raises(EngineError, match="could not be downloaded.*not checked.*Details: could not download") as e:
        OSVScanner().run(ctx(tmp_path / "w", {"package-lock.json": "{}"}, lockfiles=["package-lock.json"]))
    assert "Scanning dir" not in str(e.value)
