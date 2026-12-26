import json
from urllib.parse import urlsplit

import yaml

from .. import safe_yaml
from .base import Context, Engine, EngineError, EngineResult, FindingData

METHODS = {"get", "put", "post", "delete", "patch", "options", "head"}


def load_spec(path) -> dict:
    text = path.read_text("utf-8", "replace")
    try:
        data = json.loads(text) if path.suffix == ".json" else safe_yaml.load(text)
    except (ValueError, yaml.YAMLError, RecursionError) as e:
        raise EngineError(f"The API specification {path.name} could not be read") from e
    if not isinstance(data, dict) or not isinstance(data.get("paths"), dict):
        raise EngineError(f"The API specification {path.name} has no paths section")
    return data


class ApiSpecReview(Engine):
    id = "api-spec"
    name = "API specification review"
    purpose = "Reads your OpenAPI file for operations with no access control and unencrypted servers."
    categories = {"api"}

    def probe(self):
        return True, "built in"

    def not_applicable(self, ctx):
        return None if ctx.detection.get("api_specs") else "No OpenAPI specification was found in the upload"

    def run(self, ctx: Context) -> EngineResult:
        out, ops = [], 0
        for rel_path in ctx.detection["api_specs"]:
            ctx.check()
            ctx.step(f"Reviewing {rel_path}")
            spec = load_spec(ctx.workdir / rel_path)
            root_sec = spec.get("security")
            schemes = (spec.get("components") or {}).get("securitySchemes") or spec.get("securityDefinitions") or {}

            def add(rule, title, sev, conf, where, desc, ev, fix, cwe, rel_path=rel_path):
                out.append(FindingData(rule_id=rule, title=title, severity=sev, confidence=conf, category="api",
                                       classification="potential" if conf != "high" else "confirmed", description=desc, evidence=ev, remediation=fix,
                                       cwe=cwe, location=rel_path, component=where, references=["https://owasp.org/API-Security/editions/2023/en/0x11-t10/"],
                                       key=f"{rule}|{rel_path}|{where}", scope="api-spec"))

            for path, item in spec["paths"].items():
                if not isinstance(item, dict):
                    continue
                for method, op in item.items():
                    if method not in METHODS or not isinstance(op, dict):
                        continue
                    ops += 1
                    sec = op.get("security", root_sec)
                    if (not sec or {} in sec) and method in ("post", "put", "patch", "delete"):
                        public = any(w in path.lower() for w in ("login", "signin", "sign-in", "signup", "register", "webhook", "token", "health", "contact"))
                        if not public:
                            add("operation-without-security", f"{method.upper()} {path} declares no access control", "medium", "medium", f"{method.upper()} {path}",
                                "The specification says this operation can change data without signing in. The running API may still enforce access; that was not tested here.",
                                f"security: {json.dumps(sec) if sec is not None else 'not set'}", "Declare a security requirement for the operation and enforce it in the server.", "CWE-306")
            for srv in spec.get("servers") or []:
                url = str(srv.get("url", "")) if isinstance(srv, dict) else ""
                if url.startswith("http://") and urlsplit(url).hostname not in ("localhost", "127.0.0.1"):
                    add("server-without-tls", "The API is offered over an unencrypted connection", "medium", "high", url,
                        "A server address in the specification uses http, so requests can be read on the network.", url, "Use https and redirect http requests.", "CWE-319")
            for sname, sc in schemes.items():
                if isinstance(sc, dict) and sc.get("type") == "apiKey" and sc.get("in") == "query":
                    add("api-key-in-query", f"API key {sname} is sent in the address", "medium", "high", sname,
                        "Addresses are stored in logs, browser history and analytics, which exposes the key.", f"{sname}: in: query", "Send the key in a header.", "CWE-200")
        return EngineResult(findings=out, covers={"api-spec"}, stats={"operations_reviewed": ops})
