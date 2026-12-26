import io

import pytest
from conftest import SAMPLES, make_zip, zip_dir
from pypdf import PdfReader

from tutusec import models as m
from tutusec import service
from tutusec.config import get_settings
from tutusec.engines.base import EngineResult, FindingData, QAData
from tutusec.main import app as application
from tutusec.service import store_result


def new_app(api, name="Shop"):
    return api.post("/api/applications", json={"name": name}).json()["id"]


def put_file(api, app_id, data, name="a.zip"):
    return api.post(f"/api/applications/{app_id}/artifacts", params={"filename": name}, content=data)


def test_every_route_needs_a_session(anon):
    open_routes = {("/api/health", "get"), ("/api/session", "post")}
    checked = 0
    for path, methods in application.openapi()["paths"].items():
        for method in methods:
            if (path, method) in open_routes:
                continue
            url = path.replace("{", "").replace("}", "")
            assert anon.request(method, url).status_code == 401, (method, path)
            checked += 1
    assert checked > 25


def test_sign_in_and_throttle(anon):
    assert anon.get("/api/health").json()["service"] == "tutusec-qa"
    for _ in range(8):
        assert anon.post("/api/session", json={"access_token": "wrong"}).status_code == 401
    assert anon.post("/api/session", json={"access_token": "test-access-token-0123456789"}).status_code == 429


def test_cors_allows_only_listed_origins(anon):
    ask = lambda o: anon.options("/api/status", headers={"Origin": o, "Access-Control-Request-Method": "GET"}).headers.get("access-control-allow-origin")  # noqa: E731
    assert ask("https://qa.example.com") == "https://qa.example.com" and ask("https://evil.example") is None


def test_validation_errors_do_not_echo_input(api):
    r = api.post("/api/assessments", json={"application_id": "x", "categories": ["nope"], "login": {"password": "my-real-password"}})
    assert r.status_code == 422 and "my-real-password" not in r.text


def test_upload_validation(api):
    a = new_app(api)
    assert put_file(api, a, b"MZ", "tool.exe").status_code == 415
    assert put_file(api, a, b"").status_code == 400
    assert put_file(api, a, b"not a zip").status_code == 422
    assert put_file(api, a, make_zip({"../x": "1"})).status_code == 422
    assert put_file(api, a, b"PK\x03\x04" + b"0" * (21 * 1024 * 1024)).status_code == 413
    assert not list(get_settings().artifacts_dir.iterdir()), "refused uploads must leave nothing behind"
    r = put_file(api, a, make_zip({"a.js": "1"}), "../../etc/pass<wd>.zip")
    assert r.status_code == 201 and r.json()["filename"] == "pass_wd_.zip"


def test_assessment_rules(api):
    a = new_app(api)
    start = lambda **k: api.post("/api/assessments", json={"application_id": a, "categories": ["source"]} | k)  # noqa: E731
    assert start().status_code == 409, "nothing to test yet"
    art = put_file(api, a, make_zip({"a.py": "1"})).json()["id"]
    assert start(artifact_id=art, categories=["functional"]).status_code == 422, "there is no site to open"
    assert start(artifact_id=art, config={"test_against": "target"}).status_code == 409
    assert start(artifact_id=art, config={"api_writes": True}).status_code == 409
    r = start(artifact_id=art)
    assert r.status_code == 201 and r.json()["status"] == "queued"
    assert start(artifact_id=art).status_code == 409, "one at a time for each application"
    rid = r.json()["id"]
    assert api.get(f"/api/assessments/{rid}/report.pdf").status_code == 409
    assert api.delete(f"/api/assessments/{rid}").status_code == 409
    assert api.post(f"/api/assessments/{rid}/cancel").json()["status"] == "cancelled"
    assert api.delete(f"/api/assessments/{rid}").status_code == 204


def test_target_needs_proof(api, monkeypatch):
    a = new_app(api)
    url = f"/api/applications/{a}/target"
    assert api.put(url, json={"url": "https://example.com", "authorised": False}).status_code == 422
    monkeypatch.setattr(service, "check_target", lambda u: {"host": "example.com", "port": 443, "private": False})
    monkeypatch.setattr("tutusec.routes.applications.check_target", lambda u: None)
    t = api.put(url, json={"url": "https://example.com", "authorised": True}).json()["target"]
    assert t["verified"] is False and api.put(url + "/active", json={"allowed": True}).status_code == 409
    assert api.post("/api/assessments", json={"application_id": a, "categories": ["security"]}).status_code == 409
    pages = {"txt": (404, "")}
    monkeypatch.setattr(service, "fetch_pinned", lambda u, limit=0: pages["txt"] if u.endswith(".txt") else (200, "<html></html>"))
    assert api.post(url + "/verify").status_code == 422
    pages["txt"] = (200, "someone-else")
    assert api.post(url + "/verify").status_code == 422
    pages["txt"] = (200, t["token"] + "\n")
    assert api.post(url + "/verify").json()["target"]["verified"] is True
    active = {"application_id": a, "categories": ["security"], "config": {"active_scan": True}}
    assert api.post("/api/assessments", json=active).status_code == 409, "active tests need a second permission"
    assert api.put(url + "/active", json={"allowed": True}).json()["target"]["active_allowed"] is True
    assert api.put(url, json={"url": "https://example.com/new", "authorised": True}).json()["target"]["verified"] is False, "a new address must be proven again"


@pytest.fixture
def finished(api, db):
    """A finished assessment with one finding, one QA failure and one engine that did not run."""
    a = new_app(api, "Harbour <b>Shop</b>")
    art = put_file(api, a, zip_dir(SAMPLES / "demo-shop"), "demo-shop.zip").json()["id"]
    rid = api.post("/api/assessments", json={"application_id": a, "artifact_id": art, "categories": ["source", "dependencies"]}).json()["id"]
    row = db.get(m.Assessment, rid)
    for r in row.runs:
        r.started_at = r.finished_at = m.now()
        r.status = "completed" if r.engine == "semgrep" else "unavailable"
        r.reason = None if r.engine == "semgrep" else "osv-scanner is not installed"
        if r.engine == "semgrep":
            r.version = "1.190.0"
            store_result(db, row, r, EngineResult(findings=[FindingData(rule_id="sqli", title="Database query built from user input", severity="critical", confidence="high", classification="potential", category="source",
                         description="Data is joined into <b>SQL</b> & run", evidence="db.query('x' + q)", remediation="Use parameters", key="k", scope="s", location="src/server.js", line=11, cwe="CWE-89")],
                         qa=[QAData("functional", "Links work", "failed", "Delivery 404", "medium", "Fix the link", "/")], covers={"s"}))
    row.status, row.started_at, row.finished_at = "completed_with_gaps", m.now(), m.now()
    db.commit()
    return api, a, rid


def test_dashboard_uses_stored_results(finished):
    api, a, rid = finished
    d = api.get("/api/overview").json()
    assert d["applications_tested"] == 1 and d["open_by_severity"] == {"critical": 1} and d["attention"][0]["application_id"] == a


def test_finding_filters_and_status(finished):
    api, a, rid = finished
    count = lambda q: api.get(f"/api/findings?{q}").json()["total"]  # noqa: E731
    assert count("severity=critical") == 1 and count("severity=low") == 0 and count(f"assessment_id={rid}&application_id={a}") == 1
    assert count("q=database") == 1 and count("q=%25") == 0, "search wildcards are taken literally"
    f = api.get("/api/findings").json()["items"][0]["id"]
    r = api.patch(f"/api/findings/{f}", json={"status": "accepted_risk", "note": "Agreed with the owner"}).json()
    assert r["status"] == "accepted_risk" and "Agreed with the owner" in r["events"][0]["detail"]
    assert count("status=open") == 0 and api.get("/api/overview").json()["open_by_severity"] == {}
    assert api.patch(f"/api/findings/{f}", json={"status": "gone"}).status_code == 422
    re = api.post(f"/api/findings/{f}/retest", json={}).json()
    assert [x["engine"] for x in re["runs"]] == ["semgrep"] and re["retest_finding_id"] == f


def test_report_contents(finished):
    api, a, rid = finished
    r = api.get(f"/api/assessments/{rid}/report.pdf")
    assert r.headers["content-type"] == "application/pdf" and "attachment" in r.headers["content-disposition"]
    text = " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages).split())
    for expected in ("Harbour <b>Shop</b>", "Application details", "Summary", "Tests performed", "Tests not performed", "Retest results", "Testing limitations", "Business impact", "Node.js", "Critical", "Database query built from user input", "src/server.js", "Use parameters", "Links work", "OSV-Scanner", "not installed", "manual penetration test"):
        assert expected.lower() in text.lower(), expected
    assert "completely secure" not in text.lower() and "fully secure" not in text.lower()


def test_delete_removes_files(finished, db):
    api, a, rid = finished
    assert list(get_settings().artifacts_dir.iterdir())
    assert api.delete(f"/api/applications/{a}").status_code == 204
    assert not list(get_settings().artifacts_dir.iterdir()) and db.query(m.Finding).count() == 0 and db.query(m.Occurrence).count() == 0
    assert "application.deleted" in {e["action"] for e in api.get("/api/audit").json()}


def test_delete_all_needs_confirmation(finished):
    api, *_ = finished
    assert api.post("/api/data/delete-all", json={"confirm": "yes"}).status_code == 422
    assert api.post("/api/data/delete-all", json={"confirm": "DELETE"}).json() == {"deleted": 1} and api.get("/api/applications").json() == []


def test_missing_ai_is_explained(finished):
    api, a, rid = finished
    assert api.post(f"/api/assessments/{rid}/ai-summary").status_code == 503
    assert api.get("/api/status").json()["ai"]["available"] is False


def test_api_documentation_is_off_by_default(anon):
    assert anon.get("/api/docs").status_code == 404
    assert anon.get("/api/openapi.json").status_code == 404


def test_summary_counts_by_severity_and_week(finished):
    api = finished[0] if isinstance(finished, tuple) else finished
    data = api.get("/api/findings/summary").json()
    active = api.get("/api/findings", params={"status": ["open", "in_progress"]}).json()["total"]
    assert sum(v["open"] + v["in_progress"] for v in data.values()) == active > 0
    assert sum(v["found"] for v in data.values()) >= active
    assert api.get("/api/findings/summary", params={"application_id": "none"}).json()["critical"] == {"open": 0, "in_progress": 0, "found": 0, "fixed": 0}
