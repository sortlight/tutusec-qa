"""Built-in deterministic checks for project configuration, aimed at mistakes common in AI-assisted builds.

This covers a gap between the integrated tools. It is not a replacement for them.
"""
import base64
import json
import re

import yaml

from .. import safe_yaml
from .base import Context, Engine, EngineResult, FindingData

TEXT_LIMIT = 1_500_000
KEY_PATTERNS = [
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{40,})\b")),
    ("Stripe secret key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI API key", re.compile(r"\bsk-(?:proj-)?(?!ant-)[A-Za-z0-9_-]{32,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{20,}")),
    ("Paystack or Flutterwave secret key", re.compile(r"\b(?:sk_live_[a-f0-9]{40}|FLWSECK-[A-Za-z0-9-]{16,})")),
]
JWT = re.compile(r"\beyJ[\w-]{10,}\.(eyJ[\w-]{10,})\.[\w-]{10,}")
PUBLIC_SECRET = re.compile(r"(?m)^\s*(?:export\s+)?((?:VITE_|NEXT_PUBLIC_|REACT_APP_|EXPO_PUBLIC_|NUXT_PUBLIC_)\w*(?:SECRET|PRIVATE|SERVICE_ROLE|PASSWORD|ADMIN_KEY)\w*)\s*=\s*(\S+)")
ENV_SECRET = re.compile(r"(?m)^\s*(?:export\s+)?(\w*(?:SECRET|PASSWORD|TOKEN|PRIVATE_KEY|API_KEY|DATABASE_URL)\w*)\s*=\s*[\"']?([^\s\"'#]{8,})")
PLACEHOLDER = re.compile(r"(?i)^(?:<.*>|\$\{.*|your[-_ ]?.*|change.?me.*|replace.*|xxx+.*|example.*|placeholder.*|todo.*)$")
CODE_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php", ".rb", ".go", ".java", ".kt", ".cs", ".html", ".vue",
            ".svelte", ".json", ".yml", ".yaml", ".toml", ".sql", ".sh", ".dart", ".swift", ".properties", ".cfg", ".ini", ".rules"}


class ConfigReview(Engine):
    id = "config-review"
    name = "Configuration review"
    purpose = "Checks project files for exposed secrets, open database rules and unsafe deployment settings."
    categories = {"configuration"}

    def probe(self):
        return True, "built in"

    def run(self, ctx: Context) -> EngineResult:
        self.out: list[FindingData] = []
        self.root = ctx.workdir
        ctx.step("Reviewing project configuration")
        files, skipped = 0, set()
        for p in sorted(ctx.workdir.rglob("*")):
            if not p.is_file():
                continue
            name, base = p.relative_to(ctx.workdir).as_posix(), p.name.lower()
            is_env = base == ".env" or base.startswith(".env.")
            wanted = is_env or p.suffix.lower() in CODE_EXT | {".pem", ".key", ".map"} or base in ("dockerfile", "_headers") or base.endswith(".dockerfile")
            if not wanted:
                continue
            ctx.check()
            if p.stat().st_size > TEXT_LIMIT and p.suffix != ".map":
                skipped.add(name)
                continue
            files += 1
            text = "" if p.suffix == ".map" else p.read_text("utf-8", "replace")
            self._secrets(name, base, text, is_env)
            if base == "dockerfile" or base.endswith(".dockerfile"):
                self._dockerfile(name, text)
            elif re.fullmatch(r"(docker-)?compose[\w.-]*\.ya?ml", base):
                self._compose(name, text)
            elif base == "package.json":
                self._package(name, text)
            elif p.suffix == ".sql":
                self._supabase(name, text)
            elif base.endswith(".rules"):
                self._firebase(name, text)
            elif base == "settings.py" or re.search(r"/settings/\w+\.py$", name):
                self._django(name, text)
            elif p.suffix == ".map" and re.search(r"(^|/)(dist|build|out)/", name):
                self._add("source-map-published", "Source map included in the production build", "low", "high", name, None,
                          "The build includes a source map, which lets anyone read your original source code.", p.name,
                          "Turn off source maps for production builds, or upload them only to your error-tracking service.", "CWE-200")
        self._headers(ctx)
        return EngineResult(findings=self.out, covers={"config-review"}, uncovered_paths=skipped, stats={"files_reviewed": files},
                            caveat=f"{len(skipped)} large file(s) were not reviewed" if skipped else None, partial=bool(skipped))

    def _add(self, rule, title, severity, confidence, path, line, desc, evidence, fix, cwe, refs=(), ident=""):
        self.out.append(FindingData(
            rule_id=rule, title=title, severity=severity, confidence=confidence, category="configuration",
            classification="informational" if severity == "informational" else "confirmed" if confidence == "high" else "potential",
            description=desc, evidence=evidence, remediation=fix, cwe=cwe, location=path, line=line, component=path.rsplit("/", 1)[-1],
            references=[*refs, f"https://cwe.mitre.org/data/definitions/{cwe[4:]}.html"], key=f"{rule}|{path}|{ident}", scope="config-review"))

    @staticmethod
    def _line(text: str, pos: int) -> int:
        return text.count("\n", 0, pos) + 1

    def _secrets(self, name, base, text, is_env):
        sample = is_env and re.search(r"(example|sample|template|dist)$", base)
        if re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{40}", text):
            self._add("private-key-file", "Private key stored in the project", "high", "high", name, None,
                      "A private key is stored with the source code. Anyone who gets the code gets the key.", "-----BEGIN PRIVATE KEY----- [redacted]",
                      "Remove the key, replace it with a new one, and load it from a secret manager.", "CWE-321")
        seen = set()
        for label, rx in KEY_PATTERNS:
            for m in rx.finditer(text):
                if (label, m[0]) in seen or PLACEHOLDER.match(m[0]) or len(set(m[0])) < 8:
                    continue
                seen.add((label, m[0]))
                self._add("hardcoded-credential", f"{label} found in the project", "critical" if "/" in name and re.search(r"(^|/)(src|dist|build|public)/", name) else "high",
                          "medium", name, self._line(text, m.start()),
                          f"A value in the format of a {label} is stored in the project. Whether the key is still active was not tested.", f"{m[0][:4]}…[redacted]",
                          "Revoke the key with the provider, create a new one, and keep it in server-side environment variables.", "CWE-798",
                          ident=f"{label}|{m[0][:6]}")
        for m in JWT.finditer(text):
            try:
                claims = json.loads(base64.urlsafe_b64decode(m[1] + "=" * (-len(m[1]) % 4)))
            except ValueError:
                continue
            if isinstance(claims, dict) and claims.get("role") == "service_role":
                self._add("supabase-service-role", "Supabase service-role key found in the project", "critical", "high", name, self._line(text, m.start()),
                          "This key bypasses every row-level security rule. If it reaches the browser, anyone can read and change all of your data.",
                          "JWT with claim role=service_role [redacted]", "Rotate the key in the Supabase dashboard. Use it only in server code and use the anon key in the browser.", "CWE-798")
                break
        if is_env and not sample:
            for m in PUBLIC_SECRET.finditer(text):
                if not PLACEHOLDER.match(m[2].strip("\"'")):
                    self._add("public-secret-variable", f"{m[1]} is published to the browser", "high", "high", name, self._line(text, m.start()),
                              "Variables with this prefix are copied into the JavaScript sent to every visitor, so the value is not secret.",
                              f"{m[1]}=[redacted]", "Rename the variable without the public prefix, use it only on the server, and replace the exposed value.", "CWE-200", ident=m[1])
            hits = [m[1] for m in ENV_SECRET.finditer(text) if not PLACEHOLDER.match(m[2]) and not PUBLIC_SECRET.match(m[0])]
            if hits:
                self._add("env-file-included", "Environment file with secrets included in the project", "medium", "high", name, None,
                          "An environment file with values that look like secrets was part of the upload. If it is also in version control or a deployment, those values are exposed.",
                          "\n".join(f"{h}=[redacted]" for h in dict.fromkeys(hits[:10])), "Add the file to .gitignore, replace values that were ever committed, and share only a .env.example without values.", "CWE-798")

    def _dockerfile(self, name, text):
        users = re.findall(r"(?mi)^\s*USER\s+(\S+)", text)
        if re.search(r"(?mi)^\s*FROM\s", text) and (not users or users[-1].split(":")[0] in ("root", "0")):
            self._add("container-runs-as-root", "Container may run as root", "medium", "medium", name, None,
                      "The Dockerfile does not switch to an unprivileged user. Some base images already do, so check the base image.", f"USER instruction: {users[-1] if users else 'none'}",
                      "Create a user in the image and add a USER instruction before the start command.", "CWE-250", ["https://docs.docker.com/build/building/best-practices/#user"])
        for m in re.finditer(r"(?mi)^\s*(?:ENV|ARG)\s+(\w*(?:SECRET|PASSWORD|TOKEN|API_KEY|PRIVATE_KEY)\w*)[= ]\s*[\"']?([^\s\"']{6,})", text):
            if not m[2].startswith("$") and not PLACEHOLDER.match(m[2]):
                self._add("secret-in-image", f"{m[1]} is stored in the container image", "high", "high", name, self._line(text, m.start()),
                          "Values set with ENV or ARG stay in the image history and can be read by anyone who can pull the image.", f"{m[1]}=[redacted]",
                          "Pass the value when the container starts, or use build secrets.", "CWE-798", ident=m[1])

    def _compose(self, name, text):
        try:
            services = (safe_yaml.load(text) or {}).get("services") or {}
        except (yaml.YAMLError, AttributeError, RecursionError):
            return
        for svc, c in services.items():
            if not isinstance(c, dict):
                continue
            if c.get("privileged") is True:
                self._add("compose-privileged", f"Service {svc} runs in privileged mode", "high", "high", name, None,
                          "A privileged container can take control of the host machine.", f"{svc}: privileged: true", "Remove privileged mode and grant only the capabilities the service needs.", "CWE-250", ident=svc)
            if any("docker.sock" in str(v) for v in c.get("volumes") or []):
                self._add("compose-docker-socket", f"Service {svc} can control Docker on the host", "high", "high", name, None,
                          "Access to the Docker socket is equal to administrator access on the host.", f"{svc}: mounts docker.sock", "Remove the mount, or place a restricted socket proxy in front of it.", "CWE-250", ident=svc)
            for port in c.get("ports") or []:
                port = str(port)
                if re.fullmatch(r"(0\.0\.0\.0:)?\d+:(5432|3306|27017|6379|9200)(/tcp)?", port):
                    self._add("compose-database-exposed", f"Database port of {svc} is open on all network interfaces", "medium", "high", name, None,
                              "The database accepts connections from outside the machine.", f"{svc}: ports: {port}", f"Remove the port mapping, or bind it to this machine only: 127.0.0.1:{port.split(':', 1)[-1] if port.startswith('0') else port}", "CWE-284", ident=f"{svc}|{port}")

    def _package(self, name, text):
        try:
            pkg = json.loads(text)
            deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
        except (ValueError, AttributeError, TypeError):
            return
        loose = [f"{k}: {v}" for k, v in deps.items() if v in ("*", "latest", "x", "")]
        if loose:
            self._add("unpinned-dependency", "Dependencies accept any version", "low", "high", name, None,
                      "A future release, including a compromised one, would be installed without review.", "\n".join(loose[:15]), "Pin each package to a version range and commit the lockfile.", "CWE-1104")
        folder = (self.root / name).parent
        locks = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb", "npm-shrinkwrap.json")
        if deps and not any((d / x).exists() for d in {folder, self.root} for x in locks):
            self._add("missing-lockfile", "No dependency lockfile", "low", "high", name, None,
                      "Without a lockfile, each install can produce different package versions, and versions cannot be checked for known vulnerabilities.", f"{len(deps)} dependencies declared, no lockfile found",
                      "Run your package manager's install command and commit the lockfile it creates.", "CWE-1104")

    def _supabase(self, name, text):
        if "supabase" not in name.lower() and not re.search(r"(?i)auth\.uid\(\)|row level security", text):
            return
        enabled = {t.lower() for t in re.findall(r"(?i)alter\s+table\s+(?:only\s+)?(?:\"?public\"?\.)?\"?(\w+)\"?\s+enable\s+row\s+level\s+security", self._all_sql())}
        for m in re.finditer(r"(?i)create\s+table\s+(?:if\s+not\s+exists\s+)?(?:\"?public\"?\.)?\"?(\w+)\"?\s*\(", text):
            if m[1].lower() not in enabled:
                self._add("supabase-rls-disabled", f"Row-level security is not enabled for table {m[1]}", "high", "medium", name, self._line(text, m.start()),
                          "Supabase exposes tables in the public schema through its API. Without row-level security, anyone with the public anon key may read or change every row.",
                          m[0], f"Add: ALTER TABLE {m[1]} ENABLE ROW LEVEL SECURITY; then create policies for each allowed action.", "CWE-284", ["https://supabase.com/docs/guides/database/postgres/row-level-security"], ident=m[1].lower())

    def _all_sql(self) -> str:
        if not hasattr(self, "_sql") or self._sql[0] != self.root:
            self._sql = (self.root, "\n".join(p.read_text("utf-8", "replace") for p in self.root.rglob("*.sql") if p.is_file() and p.stat().st_size < TEXT_LIMIT))
        return self._sql[1]

    def _firebase(self, name, text):
        for i, m in enumerate(re.finditer(r"allow\s+([\w,\s]+?)\s*(?::\s*if\s+true)?\s*;", text)):
            if "if true" in m[0] or ":" not in m[0]:
                write = bool(re.search(r"write|create|update|delete", m[1]))
                self._add("firebase-open-rules", "Firebase rule gives everyone access", "critical" if write else "high", "high", name, self._line(text, m.start()),
                          f"This rule lets anyone {'read or change' if write else 'read'} data without signing in.", m[0], "Require a signed-in user and check ownership, for example: allow read: if request.auth.uid == resource.data.ownerId;",
                          "CWE-284", ["https://firebase.google.com/docs/rules/basics"], ident=str(i))

    def _django(self, name, text):
        for rx, rule, title, sev, desc, fix, cwe in (
            (r"(?m)^\s*DEBUG\s*=\s*True\b", "django-debug", "Django debug mode is on", "high", "Debug pages show source code, settings and environment details to visitors.", "Set DEBUG from an environment variable that defaults to False.", "CWE-489"),
            (r"(?m)^\s*ALLOWED_HOSTS\s*=\s*\[\s*[\"']\*[\"']", "django-allowed-hosts", "Django accepts requests for any host name", "medium", "Forged host names can poison password-reset links and caches.", "List your real domain names in ALLOWED_HOSTS.", "CWE-346"),
        ):
            if m := re.search(rx, text):
                self._add(rule, title, sev, "high", name, self._line(text, m.start()), desc, m[0].strip(), fix, cwe)

    def _headers(self, ctx: Context):
        """Look for a Content-Security-Policy only where the project declares a static host we understand."""
        hosts = [n for n in ("netlify.toml", "vercel.json", "public/_headers", "dist/_headers", "_headers", "public/_redirects") if (self.root / n).is_file()]
        if not hosts:
            return
        text = "\n".join((self.root / h).read_text("utf-8", "replace")[:TEXT_LIMIT] for h in hosts).lower()
        missing = [h for h in ("Content-Security-Policy", "X-Content-Type-Options", "Strict-Transport-Security") if h.lower() not in text]
        if missing:
            self._add("missing-security-headers", "Hosting configuration does not set recommended security headers", "low", "medium", hosts[0], None,
                      "These headers tell the browser to block common attacks. They may be set elsewhere, such as in a proxy, which was not checked.",
                      "Not found: " + ", ".join(missing), "Add the headers to your hosting configuration, for example in a _headers file.", "CWE-693", ["https://owasp.org/www-project-secure-headers/"])
