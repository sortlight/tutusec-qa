import json
import re
from pathlib import Path

from ..config import get_settings
from .base import Context, Engine, EngineError, EngineResult, FindingData, cwe_id, rel, run_tool

BUNDLED = Path(__file__).parent.parent / "rules"
LEVELS = {"CRITICAL": "critical", "HIGH": "high", "ERROR": "high", "MEDIUM": "medium", "WARNING": "medium",
          "LOW": "low", "INFO": "low", "INVENTORY": "informational", "EXPERIMENT": "informational"}


class Semgrep(Engine):
    id = "semgrep"
    name = "Semgrep"
    purpose = "Reads your source code and flags insecure patterns such as injection and unsafe rendering."
    categories = {"security", "source"}
    setup_hint = "Semgrep ships in the worker container. For a non-Docker setup, install it and set TUTUSEC_SEMGREP_BIN."

    def _community(self) -> Path | None:
        p = get_settings().semgrep_community_rules
        return p if p and p.is_dir() and any(p.rglob("*.yaml")) else None

    def probe(self):
        try:
            _, out, _ = run_tool([get_settings().semgrep_bin, "--version"], Context({}), 60,
                                 env={"SEMGREP_ENABLE_VERSION_CHECK": "0"})
        except EngineError as e:
            return False, str(e)
        rules = "bundled and community rules" if self._community() else "bundled rules"
        return True, f"{out.strip().splitlines()[-1]} with {rules}"

    def not_applicable(self, ctx):
        return None if ctx.detection.get("languages") else "The upload has no source files in a language Semgrep reads"

    def run(self, ctx: Context) -> EngineResult:
        s = get_settings()
        community = self._community()
        cmd = [s.semgrep_bin, "scan", "--json", "--metrics=off", "--disable-version-check", "--disable-nosem",
               "--no-git-ignore", "--timeout=20", "--timeout-threshold=3", "--max-target-bytes=2000000", "--jobs=2",
               f"--max-memory={s.engine_memory_mb}", f"--config={BUNDLED}"]
        if community:
            cmd.append(f"--config={community}")
        # Replaces Semgrep's default ignore list, which would silently skip folders such as tests.
        # Build output is left out only when the project also contains the source it was built from.
        root, langs = ctx.workdir, {".js", ".jsx", ".ts", ".tsx", ".py", ".php", ".vue", ".svelte", ".go", ".java", ".rb"}
        site = ctx.detection.get("site_root")
        built = site and site.rsplit("/", 1)[-1] in ("dist", "build", "out") and any(
            p.suffix in langs and not p.is_relative_to(root / site) and ".config." not in p.name for p in root.rglob("*"))
        (root / ".semgrepignore").write_text("node_modules/\n*.min.js\n" + (f"/{site}/\n" if built else ""))
        ctx.step("Reading source code")
        _, out, _ = run_tool([*cmd, "."], ctx, s.engine_timeout_seconds, cwd=ctx.workdir, ok_codes=(0, 1))
        try:
            data = json.loads(out)
        except ValueError as e:
            raise EngineError("Semgrep returned output that could not be read") from e
        return self.parse(data, ctx.workdir, bool(community))

    def parse(self, data: dict, root: Path | None, community: bool = False) -> EngineResult:
        ruleset = "community" if community else "bundled"
        seen_place: dict[tuple, FindingData] = {}
        counts: dict[str, int] = {}
        ordered = sorted(data.get("results", []), key=lambda r: (not r["check_id"].split(".")[-1].startswith("tutusec-"),
                                                                 r["path"], r["start"]["line"]))
        for r in ordered:
            meta, extra = r["extra"].get("metadata", {}), r["extra"]
            rule = r["check_id"].split(".")[-1]
            path, line = rel(r["path"], root), r["start"]["line"]
            cwe = cwe_id(meta.get("cwe"))
            place = (path, line, cwe or rule)
            if place in seen_place:
                continue
            snippet = self._snippet(root, path, line, r["end"]["line"])
            identity = f"{rule}|{path}|{' '.join(snippet.split())}"
            if cwe in ("CWE-798", "CWE-259", "CWE-321", "CWE-522"):  # the matched literal is itself the secret
                snippet = re.sub(r"([\"'`])([^\"'`\s]{6,})\1", r"\1[redacted]\1", snippet)
            severity = meta.get("tutusec_severity") or LEVELS.get(extra.get("severity", "").upper(), "medium")
            if not meta.get("tutusec_severity") and str(meta.get("impact", "")).upper() == "LOW":
                severity = "low"
            confidence = str(meta.get("confidence", "MEDIUM")).lower()
            counts[identity] = counts.get(identity, 0) + 1
            message = " ".join(extra.get("message", "").split())
            refs = meta.get("references") or []
            refs = [refs] if isinstance(refs, str) else list(refs)
            if cwe:
                refs.append(f"https://cwe.mitre.org/data/definitions/{cwe[4:]}.html")
            owned = rule.startswith("tutusec-")
            seen_place[place] = FindingData(
                rule_id=rule, cwe=cwe, severity=severity, confidence=confidence if confidence in ("high", "medium", "low") else "medium",
                classification="informational" if severity == "informational" else "unverified" if confidence == "low" else "potential",
                category=meta.get("tutusec_category", "source"),
                title=meta.get("title") or rule.replace("-", " ").replace("_", " ").capitalize(),
                description=message, location=path, line=line, component=path.rsplit("/", 1)[-1], evidence=snippet,
                remediation=meta.get("remediation") or extra.get("fix_message") or "Follow the guidance in the description and the linked reference for this rule.",
                references=list(dict.fromkeys(refs))[:5], key=f"{identity}|{counts[identity]}",
                scope="semgrep:bundled" if owned else "semgrep:community",
            )
        scanned = data.get("paths", {}).get("scanned", [])
        # Files Semgrep could not fully analyse must not be used as proof that something was fixed
        problems = {rel(str(e["path"]), root) for e in data.get("errors", []) if e.get("path")}
        skipped = {rel(str(p["path"]), root) for p in data.get("paths", {}).get("skipped", []) if p.get("path")}
        fatal = [e for e in data.get("errors", []) if not e.get("path") and str(e.get("level")) == "error"]
        if fatal and not scanned:
            raise EngineError(f"Semgrep could not run: {str(fatal[0].get('message', 'unknown error'))[:300]}")
        caveat = f"{len(problems)} file(s) could only be partly analysed: {', '.join(sorted(problems)[:5])}" if problems else None
        return EngineResult(
            findings=list(seen_place.values()), covers={"semgrep:bundled", f"semgrep:{ruleset}"},
            uncovered_paths=problems | skipped, caveat=caveat, partial=bool(problems),
            stats={"files_scanned": len(scanned), "files_partly_analysed": len(problems), "ruleset": ruleset},
        )

    @staticmethod
    def _snippet(root: Path | None, path: str, start: int, end: int) -> str:
        """Semgrep hides matched lines from anonymous users, so read them from the extracted copy."""
        if not root:
            return ""
        f = (root / path).resolve()
        if not f.is_relative_to(root.resolve()) or not f.is_file():
            return ""
        lines = f.read_text("utf-8", "replace").splitlines()[start - 1:min(end, start + 11)]
        return "\n".join(x[:400] for x in lines)
