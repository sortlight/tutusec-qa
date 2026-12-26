"""Client for the isolated runner container, plus the engines that use it."""
import base64
import io
import re
import time
import zipfile
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx

from ..config import get_settings
from ..security import redact, scope_token
from .base import Context, Engine, EngineError, EngineResult, FindingData, QAData, cwe_id

HINT = "Start the full Docker Compose stack. The runner container is required because these tests open untrusted pages."


def _client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(base_url=s.runner_url, headers={"X-Runner-Secret": s.runner_secret}, timeout=60, trust_env=False)


def probe_runner() -> dict:
    s = get_settings()
    if not s.runner_url or len(s.runner_secret) < 24:
        raise EngineError("The isolated runner is not configured")
    try:
        with _client() as c:
            r = c.get("/health", timeout=5)
            r.raise_for_status()
            return r.json()
    except httpx.HTTPError as e:
        raise EngineError("The isolated runner is not answering") from e


def site_zip(ctx: Context) -> bytes:
    root = (ctx.workdir / ctx.detection["site_root"]).resolve()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in root.rglob("*"):
            if p.is_file() and p.resolve().is_relative_to(root):
                zf.write(p, p.relative_to(root).as_posix())
    return buf.getvalue()


def uses_upload(ctx: Context) -> bool:
    return bool(ctx.workdir and ctx.detection.get("site_root")) and ctx.config.get("test_against") != "target"


def browse_target(ctx: Context) -> str | None:
    return get_settings().runner_site_url + "/" if uses_upload(ctx) else ctx.target_url


def no_site(ctx: Context) -> str | None:
    return None if browse_target(ctx) else "No built site was found in the upload and no verified target address is set"


def publish_site(ctx: Context) -> None:
    with _client() as c:
        if c.put("/site", content=site_zip(ctx)).status_code != 200:
            raise EngineError("The built site could not be loaded into the isolated runner")


def clear_site() -> None:
    try:
        with _client() as c:
            c.delete("/site")
    except httpx.HTTPError:
        pass


def egress(url: str, ttl: int) -> dict:
    """Proxy settings for a remote target. Without the scope proxy, remote testing is refused."""
    s = get_settings()
    if not s.scope_proxy_url:
        raise EngineError("Remote testing needs the scope proxy, which is not configured")
    return {"proxy": s.scope_proxy_url, "scope": scope_token(url, ttl)}


def run_job(ctx: Context, payload: dict) -> dict:
    limit = get_settings().engine_timeout_seconds
    payload["limit"] = min(limit, 600)
    try:
        with _client() as c:
            for _ in range(30):
                r = c.post("/jobs", json=payload)
                if r.status_code != 409:
                    break
                ctx.check()
                time.sleep(2)
            if r.status_code != 202:
                raise EngineError(f"The runner refused the job: {r.json().get('error', r.status_code)}")
            job = r.json()["id"]
            try:
                while True:
                    ctx.check()
                    state = c.get(f"/jobs/{job}").json()
                    if state.get("status") == "done":
                        return state["result"]
                    if state.get("status") != "running":
                        raise EngineError(state.get("error", "The test was stopped"))
                    time.sleep(0.5)
            except BaseException:
                c.delete(f"/jobs/{job}")
                raise
    except httpx.HTTPError as e:
        raise EngineError("The isolated runner stopped answering") from e


class _BrowserEngine(Engine):
    job_type = ""
    category = ""
    kinds = {"source"}
    setup_hint = HINT

    def not_applicable(self, ctx):
        return no_site(ctx)

    def run(self, ctx: Context) -> EngineResult:
        upload = uses_upload(ctx)
        url = browse_target(ctx)
        payload = {"type": self.job_type, "url": url, "max_pages": ctx.config.get("max_pages", 6),
                   "interactive": upload or (ctx.active_allowed and ctx.config.get("interactive", False))}
        if self.job_type == "functional" and ctx.secrets.get("login"):
            payload["login"] = ctx.secrets["login"]
        if upload:
            ctx.step("Loading the built site into the isolated runner")
            publish_site(ctx)
        else:
            payload |= egress(url, 900)
        ctx.step("Opening pages in the browser")
        try:
            data = run_job(ctx, payload)
        finally:
            if upload:
                clear_site()
        base = get_settings().runner_site_url if upload else ""
        qa = [QAData(category=self.category, name=redact(r["name"]), status=r["status"], severity=r["severity"],
                     detail=redact(r["detail"].replace(base, "") if base else r["detail"]), remediation=r["remediation"],
                     url=(r["url"] or "").removeprefix(base) or None, help_url=r["help_url"],
                     screenshot=base64.b64decode(r["screenshot"]) if r["screenshot"] else None) for r in data["results"]]
        blocked = data["stats"].get("blocked_origins")
        return EngineResult(qa=qa, stats=data["stats"] | {"tested": "uploaded build" if upload else url},
                            caveat=f"Requests to other sites were blocked during the test: {', '.join(blocked[:5])}. Features that depend on them were not covered." if blocked else None)


class PlaywrightQA(_BrowserEngine):
    id = "playwright"
    name = "Playwright"
    purpose = "Opens your pages in a real browser and tests loading, links, forms, buttons, phone layout and sign-in."
    categories = {"functional"}
    job_type = category = "functional"

    def probe(self):
        try:
            return True, probe_runner()["playwright"]
        except EngineError as e:
            return False, str(e)


class AxeAccessibility(_BrowserEngine):
    id = "axe"
    name = "axe-core"
    purpose = "Checks pages against automatically testable WCAG accessibility rules."
    categories = {"accessibility"}
    job_type = category = "accessibility"

    def probe(self):
        try:
            return True, probe_runner()["axe"]
        except EngineError as e:
            return False, str(e)


ST = {  # check -> (severity, confidence, class, cwe, title, fix)
    "ST401": ("high", "high", "confirmed", "CWE-306", "Protected operation answers without valid sign-in", "Check the credential on the server before running the operation, and return 401 when it is missing or wrong."),
    "ST203": ("medium", "medium", "potential", "CWE-306", "Required header is not enforced", "Reject requests that leave out a required header."),
    "ST101": ("medium", "high", "confirmed", "CWE-755", "Unexpected input causes a server error", "Validate input and return a 400 response with a short message. Handle the exception that causes the failure."),
    "ST201": ("low", "medium", "potential", "CWE-20", "Input outside the specification is accepted", "Validate each value against the specification on the server."),
}


class Schemathesis(Engine):
    id = "schemathesis"
    name = "Schemathesis"
    purpose = "Generates requests from your OpenAPI file and checks how the running API responds."
    categories = {"api"}
    setup_hint = HINT

    def probe(self):
        try:
            return True, probe_runner()["schemathesis"]
        except EngineError as e:
            return False, str(e)

    def not_applicable(self, ctx):
        if not ctx.detection.get("api_specs"):
            return "No OpenAPI specification was found in the upload"
        return None if ctx.target_url else "Testing a running API needs a verified target address"

    def run(self, ctx: Context) -> EngineResult:
        rel_path = ctx.config.get("api_spec") or ctx.detection["api_specs"][0]
        if rel_path not in ctx.detection["api_specs"]:
            raise EngineError("The selected API specification is not in the upload")
        spec = ctx.workdir / rel_path
        writes = bool(ctx.active_allowed and ctx.config.get("api_writes"))
        ctx.step("Sending generated requests to the API")
        data = run_job(ctx, {"type": "api", "spec": spec.read_text("utf-8", "replace"), "spec_ext": spec.suffix, "url": ctx.target_url,
                             "max_examples": 20, "allow_writes": writes, "auth_header": ctx.secrets.get("api_auth_header")} | egress(ctx.target_url, 900))
        return self.parse(data, writes)

    def parse(self, data: dict, writes: bool = True) -> EngineResult:
        ops = data["summary"].get("operations") or {}
        if not ops.get("tested"):
            raise EngineError("No API operation could be tested. If the API only has write operations, allow write requests in the assessment options.")
        found: dict[tuple, FindingData] = {}
        qa: list[QAData] = []
        root = ElementTree.fromstring(data["junit"]) if data["junit"] else None  # noqa: S314 - produced by our own tool, and expat ignores external entities
        for case in root.iter("testcase") if root is not None else ():
            op, bad, conformance = case.get("name", ""), False, []
            for f in case.iter("failure"):
                for block in re.split(r"(?m)^\d+\. Test Case ID: ", f.text or "")[1:]:
                    if "curl -X TRACE" in block:
                        continue
                    for code, title in re.findall(r"(?m)^- (ST\d+) (.+)$", block):
                        bad = True
                        evidence = block.split("\n", 1)[-1].strip()
                        if code not in ST:
                            conformance.append(title)
                            continue
                        sev, conf, cls, cwe, name, fix = ST[code]
                        found.setdefault((code, op), FindingData(
                            rule_id=code, title=f"{name}: {op}", severity=sev, confidence=conf, classification=cls, category="api", cwe=cwe,
                            description=f"Schemathesis reported: {title}. The request and response below show what happened.", evidence=evidence[:3000],
                            component=op, location=op, remediation=fix, key=f"{code}|{op}", scope="schemathesis:write" if not op.startswith("GET ") else "schemathesis:read",
                            references=[f"https://cwe.mitre.org/data/definitions/{cwe[4:]}.html"]))
            if conformance:
                qa.append(QAData("api", f"{op} matches its specification", "failed", "\n".join(dict.fromkeys(conformance)), "low", "Update the specification or the API so they agree.", op))
            elif not bad:
                qa.append(QAData("api", f"{op} matches its specification", "passed", url=op))
        gaps = []
        if not writes:
            gaps.append("Operations that change data were not tested, because write requests were not allowed.")
        if data["summary"].get("stop_reason") not in (None, "completed", "finished"):
            gaps.append("The run stopped before every planned request was sent.")
        done = not (data["summary"].get("errors") or gaps[1:])
        return EngineResult(findings=list(found.values()), qa=qa, covers=({"schemathesis:read"} | ({"schemathesis:write"} if writes else set())) if done else set(),
                            stats={"operations_tested": ops.get("tested"), "operations_total": ops.get("total"), "requests": (data["summary"].get("test_cases") or {}).get("generated")},
                            caveat=" ".join(gaps) or None, partial=not done)


# Header rules describe the server. For an uploaded build that server is our own test server, so they are left out.
SERVER_RULES = {"10010", "10011", "10015", "10019", "10020", "10021", "10035", "10036", "10037", "10038", "10049", "10050", "10054", "10055", "10061", "10063", "10098", "90004", "90033", "10096"}


class Zap(Engine):
    id = "zap"
    name = "OWASP ZAP"
    purpose = "Browses the running site, inspects its responses and, when you allow it, sends attack-style requests."
    categories = {"security"}
    setup_hint = "Start the full Docker Compose stack, which includes the ZAP container."

    def _get(self, c: httpx.Client, path: str, **params) -> dict:
        r = c.get(f"/JSON/{path}/", params=params)
        if r.status_code != 200:
            raise EngineError(f"ZAP refused {path}: {r.json().get('message', r.status_code) if 'json' in r.headers.get('content-type', '') else r.status_code}")
        return r.json()

    def _client(self):
        s = get_settings()
        return httpx.Client(base_url=s.zap_url, headers={"X-ZAP-API-Key": s.zap_api_key}, timeout=60, trust_env=False)

    def probe(self):
        s = get_settings()
        if not s.zap_url or not s.zap_api_key:
            return False, "ZAP is not configured"
        try:
            with self._client() as c:
                version = self._get(c, "core/view/version", )["version"]
                self._get(c, "core/view/mode")
                return True, version
        except (httpx.HTTPError, EngineError, ValueError, KeyError):
            return False, "ZAP is not answering. It can take a minute to start."

    def not_applicable(self, ctx):
        return no_site(ctx)

    def run(self, ctx: Context) -> EngineResult:
        upload, url = uses_upload(ctx), browse_target(ctx)
        active = bool(ctx.config.get("active_scan")) and (upload or ctx.active_allowed)
        if upload:
            ctx.step("Loading the built site into the isolated runner")
            publish_site(ctx)
        started = []
        try:
            with self._client() as c:
                g = lambda p, **k: self._get(c, p, **k)  # noqa: E731
                g("core/action/newSession", overwrite="true")
                if upload:
                    g("network/action/setHttpProxyEnabled", enabled="false")
                else:
                    e = egress(url, get_settings().engine_timeout_seconds + 300)
                    p = urlsplit(e["proxy"])
                    g("network/action/setHttpProxy", host=p.hostname, port=p.port, realm="", username="scope", password=e["scope"])
                    g("network/action/setHttpProxyAuthEnabled", enabled="true")
                    g("network/action/setHttpProxyEnabled", enabled="true")
                base = "{0.scheme}://{0.netloc}".format(urlsplit(url))
                cid = g("context/action/newContext", contextName="scope")["contextId"]
                g("context/action/includeInContext", contextName="scope", regex=re.escape(base) + "(/.*)?")
                g("context/action/excludeFromContext", contextName="scope", regex=r"(?i).*(log-?out|sign-?out|delete|remove).*")
                g("core/action/setMode", mode="protect")
                g("spider/action/setOptionMaxDuration", Integer=3)
                g("spider/action/setOptionThreadCount", Integer=2)
                g("spider/action/setOptionPostForm", Boolean="false")
                try:
                    g("core/action/accessUrl", url=url, followRedirects="false")
                except EngineError as e:
                    raise EngineError("ZAP could not open the target address") from e
                ctx.step("Browsing the site")
                sid = g("spider/action/scan", url=url, maxChildren=30, recurse="true", contextName="scope")["scan"]
                started.append(("spider", sid))
                self._wait(ctx, lambda: int(g("spider/view/status", scanId=sid)["status"]) >= 100)
                self._wait(ctx, lambda: int(g("pscan/view/recordsToScan")["recordsToScan"]) == 0)
                if active:
                    ctx.step("Sending attack-style requests")
                    for opt, val in (("ThreadPerHost", 2), ("DelayInMs", 50), ("MaxScanDurationInMins", 8), ("MaxRuleDurationInMins", 1)):
                        g(f"ascan/action/setOption{opt}", Integer=val)
                    aid = g("ascan/action/scan", url=url, recurse="true", inScopeOnly="true", contextId=cid)["scan"]
                    started.append(("ascan", aid))
                    self._wait(ctx, lambda: int(g("ascan/view/status", scanId=aid)["status"]) >= 100,
                               lambda: ctx.step(f"Sending attack-style requests ({g('ascan/view/status', scanId=aid)['status']}%)"))
                urls = g("core/view/urls", baseurl=base)["urls"]
                seen = g("core/view/messages", baseurl=base, start=0, count=5)["messages"]
                if not any(re.match(r"HTTP/\S+ [2345]", m.get("responseHeader", "")) and "X-Tutusec-Scope" not in m.get("responseHeader", "") for m in seen):
                    raise EngineError("ZAP received no usable answer from the target")
                alerts = g("core/view/alerts", baseurl=base, start=0, count=5000)["alerts"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise EngineError("ZAP stopped answering during the scan") from e
        finally:
            self._stop(started)
            if upload:
                clear_site()
        return self.parse(alerts, base, upload, active, len(urls), url)

    def _wait(self, ctx, done, tick=lambda: None):
        deadline = time.monotonic() + get_settings().engine_timeout_seconds
        while not done():
            ctx.check()
            if time.monotonic() > deadline:
                raise EngineError("ZAP reached the time limit before the scan finished")
            tick()
            time.sleep(1)

    def _stop(self, started):
        try:
            with self._client() as c:
                for kind, sid in started:
                    c.get(f"/JSON/{kind}/action/stop/", params={"scanId": sid})
                c.get("/JSON/network/action/setHttpProxyEnabled/", params={"enabled": "false"})
        except httpx.HTTPError:
            pass

    def parse(self, alerts, base, upload, active, url_count=0, tested="") -> EngineResult:
        where = "upload" if upload else base
        groups: dict[tuple, list[dict]] = {}
        dropped = set()
        for a in alerts:
            plugin = a["pluginId"]
            if upload and plugin in SERVER_RULES:
                dropped.add(a["alert"])
                continue
            path = a["url"].removeprefix(base).split("?")[0] or "/"
            groups.setdefault((plugin, a["alertRef"], path, a["param"]) if a["risk"] == "High" else (plugin, a["alertRef"]), []).append(a)
        out = []
        for key, items in groups.items():
            a = items[0]
            sev = {"High": "high", "Medium": "medium", "Low": "low"}.get(a["risk"], "informational")
            conf = {"High": "high", "Confirmed": "high", "User Confirmed": "high", "Medium": "medium"}.get(a["confidence"], "low")
            is_active = int(a["pluginId"]) >= 20000 and int(a["pluginId"]) < 90000 or a.get("attack")
            cwe = f"CWE-{a['cweid']}" if a.get("cweid", "-1") not in ("-1", "0", "") else ""
            places = list(dict.fromkeys(i["url"].removeprefix(base) or "/" for i in items))
            ev = [f"{a['method']} {places[0]}"]
            ev += [f"{label}: {a[k][:500]}" for label, k in (("Parameter", "param"), ("Request sent", "attack"), ("Seen in response", "evidence"), ("Detail", "other")) if a.get(k)]
            if len(places) > 1:
                ev.append(f"Also seen at {len(places) - 1} more address(es): {', '.join(places[1:6])}")
            out.append(FindingData(
                rule_id=f"ZAP-{a['alertRef']}", title=a["alert"], severity=sev, confidence=conf, cwe=cwe, category="security",
                classification="informational" if sev == "informational" else "confirmed" if conf == "high" else "unverified" if conf == "low" else "potential",
                description=a["description"], evidence="\n".join(ev), component=a.get("param") or places[0], location=places[0],
                remediation=a["solution"], references=[r for r in re.split(r"\s+", a.get("reference", "")) if r.startswith("http")][:4],
                key="|".join([where, *map(str, key)]), scope=f"zap:{'active' if is_active else 'passive'}:{where}"))
        covers = {f"zap:passive:{where}"} | ({f"zap:active:{where}"} if active else set())
        return EngineResult(findings=out, covers=covers, stats={"addresses_visited": url_count, "active_scan": active, "tested": "uploaded build" if upload else tested},
                            caveat="Server header checks were left out, because the uploaded build was served by the test runner and not by your own hosting." if upload else None)


class MobSF(Engine):
    id = "mobsf"
    name = "MobSF"
    purpose = "Unpacks an Android or iOS package and inspects its manifest, certificate, code and binaries."
    categories = {"security"}
    kinds = {"android", "ios"}
    setup_hint = "Start Docker Compose with the mobile profile: docker compose --profile mobile up -d"
    FIX = {
        "manifest": "Change the setting in AndroidManifest.xml or the Gradle configuration.", "certificate": "Update the signing configuration and sign the release again.",
        "network": "Tighten the network security configuration so all traffic uses trusted https connections.", "code": "Review each listed file and replace the pattern with the safe alternative described in the reference.",
        "binary": "Enable the protection in the compiler or build settings and rebuild.", "secrets": "Remove the values from the app, replace any that are real, and keep them on a server.",
        "permissions": "Remove permissions the app does not need.", "ats": "Remove the App Transport Security exception from Info.plist.",
    }

    def _client(self, timeout=60):
        s = get_settings()
        return httpx.Client(base_url=s.mobsf_url, headers={"X-Mobsf-Api-Key": s.mobsf_api_key}, timeout=timeout, trust_env=False)

    def probe(self):
        s = get_settings()
        if not s.mobsf_url or not s.mobsf_api_key:
            return False, "MobSF is not configured"
        try:
            with self._client(5) as c:
                r = c.get("/api/v1/scans")
                return (True, "ready") if r.status_code == 200 else (False, "MobSF refused the API key" if r.status_code == 401 else f"MobSF answered with status {r.status_code}")
        except httpx.HTTPError:
            return False, "MobSF is not running"

    def run(self, ctx: Context) -> EngineResult:
        import concurrent.futures as cf

        name = "upload.apk" if ctx.detection["kind"] == "android" else "upload.ipa"
        with self._client(get_settings().engine_timeout_seconds) as c, cf.ThreadPoolExecutor(1) as pool:
            digest = None
            try:
                ctx.step("Sending the package to MobSF")
                with open(ctx.artifact_path, "rb") as f:
                    up = c.post("/api/v1/upload", files={"file": (name, f, "application/octet-stream")})
                if up.status_code != 200:
                    raise EngineError(f"MobSF did not accept the package (status {up.status_code})")
                digest = up.json()["hash"]
                ctx.step("Analysing the package")
                job = pool.submit(c.post, "/api/v1/scan", data={"hash": digest, "re_scan": "1"})
                while not job.done():
                    ctx.check()
                    time.sleep(0.5)
                r = job.result()
                report = r.json() if r.status_code == 200 else {}
                if not report.get("appsec"):
                    raise EngineError(f"MobSF could not analyse the package (status {r.status_code})")
                return self.parse(report)
            except (httpx.HTTPError, ValueError, KeyError) as e:
                raise EngineError("MobSF stopped answering during the analysis") from e
            finally:
                if digest:
                    try:
                        c.post("/api/v1/delete_scan", data={"hash": digest}, timeout=20)
                    except httpx.HTTPError:
                        pass

    def parse(self, r: dict) -> EngineResult:
        code = {m["metadata"]["description"].strip(): (rule, m) for rule, m in ((r.get("code_analysis") or {}).get("findings") or {}).items()}
        out, used = [], {}
        package = r.get("package_name") or r.get("bundle_id") or r.get("app_name") or "application"
        for level, sev in (("high", "high"), ("warning", "medium"), ("info", "informational"), ("hotspot", "informational")):
            for item in (r.get("appsec") or {}).get(level) or []:
                section = str(item.get("section", "general"))
                desc = str(item.get("description") or "")
                title = re.sub(r"<[^>]+>", "", str(item.get("title") or desc)).strip()
                rule, match = next(((k, m) for d, (k, m) in code.items() if d and d in (title, desc.strip())), (None, None))
                meta = match["metadata"] if match else {}
                files = match.get("files", {}) if match else {}
                cwe = cwe_id(meta.get("cwe"))
                ident = f"{section}|{rule or title}"
                used[ident] = used.get(ident, 0) + 1
                where = next(iter(files), None)
                line = re.match(r"\d+", str(files[where])) if where else None
                refs = [x for x in (meta.get("ref"), f"https://cwe.mitre.org/data/definitions/{cwe[4:]}.html" if cwe else None) if x]
                out.append(FindingData(
                    rule_id=f"mobsf-{rule or section}", title=title.split(". ")[0][:200], severity=sev, confidence="medium", cwe=cwe, category="security",
                    classification="informational" if sev == "informational" else "potential", description=re.sub(r"<[^>]+>", " ", desc) or title,
                    evidence="\n".join(f"{f}: line {ln}" for f, ln in list(files.items())[:15]) or f"Reported by the {section} analysis of {package}.",
                    component=package, location=where or f"{section} ({package})", line=int(line[0]) if line else None,
                    remediation=self.FIX.get(section, "Review the item with the linked reference and correct it in the next release."), references=refs or ["https://mas.owasp.org/MASVS/"],
                    key=f"{ident}|{used[ident]}", scope="mobsf"))
        return EngineResult(findings=out, covers={"mobsf"}, stats={"package": package, "version": r.get("version_name") or r.get("app_version"), "mobsf_version": r.get("version"),
                            "target_sdk": r.get("target_sdk"), "min_sdk": r.get("min_sdk")}, caveat="Only static analysis was run. Dynamic analysis needs an emulator or device, which is not connected.")
