import json
import re
from datetime import UTC, datetime
from pathlib import Path

from ..config import get_settings
from .base import Context, Engine, EngineError, EngineResult, FindingData, rel, run_tool


def score_to_severity(score: float) -> str:
    return "critical" if score >= 9 else "high" if score >= 7 else "medium" if score >= 4 else "low"


def plain(text: str, limit: int = 700) -> str:
    """Advisories are written in Markdown. Keep the opening prose and drop code, tables, links and headings."""
    text = re.sub(r"```.*?(```|\Z)", "", text or "", flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    kept: list[str] = []
    for block in re.split(r"\n\s*\n|\n(?=#)", text):
        lines = [x for x in block.splitlines() if not re.match(r"\s*(#|\||[-=]{3,}|https?://)", x)]
        block = " ".join(" ".join(lines).replace("`", "").replace("**", "").split())
        if len(block) > 25:
            if kept and sum(map(len, kept)) + len(block) > limit:
                break
            kept.append(block)
    out = "\n\n".join(kept)
    return out if len(out) <= limit * 2 else out[: limit * 2].rsplit(". ", 1)[0] + "."


class OSVScanner(Engine):
    id = "osv"
    name = "OSV-Scanner"
    purpose = "Compares your dependency versions with the OSV database of published vulnerabilities."
    categories = {"dependencies"}
    setup_hint = "OSV-Scanner ships in the worker container. For a non-Docker setup, install it and set TUTUSEC_OSV_BIN."

    def probe(self):
        s = get_settings()
        try:
            _, out, err = run_tool([s.osv_bin, "--version"], Context({}), 30)
        except EngineError as e:
            return False, str(e)
        line = next((x for x in (out + err).splitlines() if "version" in x), "installed")
        return True, line.split(":")[-1].strip() + (" with local database" if s.osv_offline else "")

    def not_applicable(self, ctx):
        return None if ctx.detection.get("lockfiles") else "No dependency lockfile was found in the upload"

    def run(self, ctx: Context) -> EngineResult:
        s = get_settings()
        config = s.work_dir / "osv-empty.toml"  # overrides any ignore list shipped inside the upload
        config.write_text("")
        cmd = [s.osv_bin, "scan", "source", "--recursive", "--no-ignore", "--format=json", f"--config={config.resolve()}"]
        env = {}
        if s.osv_offline:
            s.osv_db_dir.mkdir(parents=True, exist_ok=True)
            cmd += ["--offline-vulnerabilities", "--download-offline-databases", "--no-resolve"]
            env["OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"] = str(s.osv_db_dir.resolve())
        ctx.step("Checking dependency versions")
        stale = None
        try:
            code, out, err = run_tool([*cmd, "."], ctx, s.engine_timeout_seconds, cwd=ctx.workdir, env=env, ok_codes=(0, 1, 128))
        except EngineError as e:
            if not s.osv_offline and "api.osv.dev" in str(e):
                raise EngineError("OSV-Scanner could not reach osv.dev, so dependencies were not checked. Check the server's internet "
                                  "connection and run the assessment again.") from e
            saved = [p.stat().st_mtime for p in s.osv_db_dir.rglob("all.zip")] if s.osv_offline else []
            if not saved:
                if s.osv_offline:
                    detail = str(e).strip().splitlines()[-1][:300]
                    raise EngineError(f"The vulnerability database could not be downloaded, so dependencies were not checked. Check the server's internet connection and run the assessment again. Details: {detail}") from e
                raise
            # The refresh failed but an earlier copy exists: use it and say how old it is.
            stale = f"The vulnerability database could not be refreshed. A copy saved on {datetime.fromtimestamp(min(saved), UTC):%d %B %Y} was used."
            cmd.remove("--download-offline-databases")
            code, out, err = run_tool([*cmd, "."], ctx, s.engine_timeout_seconds, cwd=ctx.workdir, env=env, ok_codes=(0, 1, 128))
        if code == 128:
            raise EngineError("OSV-Scanner found no packages it could read in the lockfiles")
        try:
            data = json.loads(out)
        except ValueError as e:
            raise EngineError("OSV-Scanner returned output that could not be read") from e
        result = self.parse(data, ctx.workdir)
        result.stats["lockfiles"] = len(ctx.detection["lockfiles"])
        result.stats["database"] = "local copy" if s.osv_offline else "osv.dev"
        if stale:
            result.caveat = stale
        elif "failed resolution" in err:
            result.caveat = "Indirect dependencies of some manifests could not be resolved, so only listed packages were checked."
        result.partial = bool(result.caveat)
        return result

    def parse(self, data: dict, root: Path | None) -> EngineResult:
        findings: list[FindingData] = []
        for source in data.get("results") or []:
            manifest = rel(source["source"]["path"], root)
            for pkg in source.get("packages", []):
                info = pkg["package"]
                vulns = {v["id"]: v for v in pkg.get("vulnerabilities", [])}
                for group in pkg.get("groups", []):
                    ids = group.get("ids", [])
                    aliases = group.get("aliases") or ids
                    members = [vulns[i] for i in ids if i in vulns] or [{"id": ids[0]}]
                    v = next((m for m in members if m.get("summary")), members[0])
                    fixed = sorted({e["fixed"] for m in members for a in m.get("affected", [])
                                    if a.get("package", {}).get("name", "").lower() == info["name"].lower()
                                    for r in a.get("ranges", []) if r.get("type") != "GIT" for e in r.get("events", []) if "fixed" in e})
                    try:
                        score = float(group.get("max_severity") or 0)
                    except ValueError:
                        score = 0
                    label = str(v.get("database_specific", {}).get("severity", "")).lower()
                    if score:
                        severity = score_to_severity(score)
                    else:
                        severity = {"critical": "critical", "high": "high", "moderate": "medium", "medium": "medium", "low": "low"}.get(label, "medium")
                    malicious = any(i.startswith("MAL-") for i in aliases)
                    cve = next((a for a in aliases if a.startswith("CVE-")), ids[0])
                    refs = [f"https://osv.dev/vulnerability/{ids[0]}"] + [r["url"] for r in v.get("references", []) if r.get("type") == "ADVISORY"]
                    findings.append(FindingData(
                        rule_id=cve, cwe="CWE-1104", category="dependencies", severity="critical" if malicious else severity,
                        confidence="high", classification="confirmed",
                        title=f"{info['name']} {info['version']}: {(v.get('summary') or '').replace('`', '') or 'published vulnerability ' + cve}",
                        component=f"{info['name']} {info['version']} ({info['ecosystem']})", location=manifest,
                        description=plain(v.get("details", "")) or v.get("summary") or "See the linked advisory.",
                        evidence=f"{manifest} lists {info['name']} {info['version']}.\nThis version is in the affected range of {', '.join(aliases[:6])}."
                                 + (f"\nCVSS score: {score}" if score else "\nThe advisory has no CVSS score.")
                                 + "\nThe vulnerable version is confirmed. Whether your code reaches the affected function was not tested.",
                        remediation=("Remove this package now, rotate credentials used on machines that installed it." if malicious else
                                     f"Upgrade {info['name']} to a fixed version. Versions with a fix: {', '.join(fixed[:6])}." if fixed else
                                     f"No fixed version is published. Consider replacing {info['name']} or limiting its use."),
                        references=list(dict.fromkeys(refs))[:5], key=f"{info['ecosystem']}|{info['name']}|{ids[0]}|{manifest}", scope="osv",
                    ))
        return EngineResult(findings=findings, covers={"osv"}, stats={"vulnerabilities": len(findings)})
