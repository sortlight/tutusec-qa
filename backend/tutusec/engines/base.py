"""Contract every scanner adapter follows.

Adapters report exactly what their tool returned. They raise EngineError when a tool fails; there is no path
that turns a failure or a missing tool into a result.
"""
import hashlib
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..security import redact

SEVERITIES = ["critical", "high", "medium", "low", "informational"]


class EngineError(RuntimeError):
    """The engine did not finish. The message is shown to the user."""


class Cancelled(Exception):
    pass


@dataclass
class FindingData:
    rule_id: str
    title: str
    severity: str
    confidence: str
    classification: str
    category: str
    description: str
    key: str  # stable identity of the issue within the application
    component: str | None = None
    location: str | None = None
    line: int | None = None
    evidence: str = ""
    impact: str = ""
    remediation: str = ""
    references: list[str] = field(default_factory=list)
    cwe: str = ""
    scope: str = ""

    def __post_init__(self):
        assert self.severity in SEVERITIES, self.severity
        self.title = redact(self.title)[:300]
        self.evidence = redact(self.evidence)[:6000]
        self.description = redact(self.description)[:6000]


@dataclass
class QAData:
    category: str
    name: str
    status: str
    detail: str = ""
    severity: str | None = None
    remediation: str = ""
    url: str | None = None
    help_url: str | None = None
    screenshot: bytes | None = None


@dataclass
class EngineResult:
    findings: list[FindingData] = field(default_factory=list)
    qa: list[QAData] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    covers: set[str] = field(default_factory=set)  # finding scopes a clean result can prove resolved
    uncovered_paths: set[str] = field(default_factory=set)
    caveat: str | None = None  # limits the reader should know about
    partial: bool = False  # part of the input that should have been covered was not


@dataclass
class Context:
    detection: dict
    workdir: Path | None = None
    artifact_path: Path | None = None
    artifact_name: str = ""
    target_url: str | None = None  # only ever set after authorisation was verified
    active_allowed: bool = False
    config: dict = field(default_factory=dict)
    secrets: dict = field(default_factory=dict)
    cancelled: Callable[[], bool] = lambda: False
    step: Callable[[str], None] = lambda _: None

    def check(self):
        if self.cancelled():
            raise Cancelled


class Engine:
    id = ""
    name = ""
    purpose = ""
    categories: set[str] = set()
    kinds: set[str] = {"source"}
    setup_hint = ""

    def probe(self) -> tuple[bool, str]:
        """(available, version-or-reason). Must do a real check against the tool."""
        raise NotImplementedError

    def not_applicable(self, ctx: Context) -> str | None:
        """Reason this engine cannot say anything about the input, or None."""
        return None

    def run(self, ctx: Context) -> EngineResult:
        raise NotImplementedError


def fingerprint(engine: str, key: str) -> str:
    return hashlib.sha256(f"{engine}\0{key}".encode()).hexdigest()


def run_tool(cmd: list[str], ctx: Context, timeout: int, cwd: Path | None = None, env: dict | None = None,
             ok_codes: tuple[int, ...] = (0,)) -> tuple[int, str, str]:
    """Run a scanner with a minimal environment, a time limit and resource limits, killing the whole group on exit."""
    keep = ("PATH", "LANG", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy", "SSL_CERT_FILE")
    with tempfile.TemporaryDirectory(prefix="tutusec-tool-") as home:
        full_env = {k: os.environ[k] for k in keep if k in os.environ} | {"HOME": home, "TMPDIR": home} | (env or {})
        out_path, err_path = Path(home, "stdout"), Path(home, "stderr")
        with open(out_path, "wb") as out, open(err_path, "wb") as err:
            try:
                proc = subprocess.Popen(cmd, cwd=cwd, env=full_env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                        start_new_session=True)
            except OSError as e:
                raise EngineError(f"{Path(cmd[0]).name} could not be started") from e
            try:
                if sys.platform == "linux":
                    import resource

                    for limit, value in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 512 * 1024**2),
                                         (resource.RLIMIT_NOFILE, 4096), (resource.RLIMIT_CPU, timeout * 4)):
                        try:
                            resource.prlimit(proc.pid, limit, (value, value))
                        except (ProcessLookupError, PermissionError, ValueError):
                            break
                deadline = time.monotonic() + timeout
                while proc.poll() is None:
                    ctx.check()
                    if time.monotonic() > deadline:
                        raise EngineError(f"{Path(cmd[0]).name} was stopped after reaching the {f'{timeout // 60} minute' if timeout >= 60 else f'{timeout} second'} limit")
                    time.sleep(0.25)
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                proc.wait()
        stdout = out_path.read_text("utf-8", "replace")
        stderr = err_path.read_text("utf-8", "replace")
        if proc.returncode not in ok_codes:
            tail = redact(stderr.strip()[-600:]).replace(home, "").replace(f"{cwd}/" if cwd else "\0", "")
            raise EngineError(f"{Path(cmd[0]).name} exited with code {proc.returncode}. {tail}")
        return proc.returncode, stdout, stderr


def rel(path: str, root: Path | None) -> str:
    if root:
        for r in (str(root), str(root.resolve())):
            path = path.removeprefix(r)
            path = path.removeprefix(r.lstrip("/"))
    return path.removeprefix("./").lstrip("/")


def cwe_id(value) -> str:
    text = " ".join(value) if isinstance(value, list) else str(value or "")
    m = re.search(r"CWE-(\d+)", text)
    return f"CWE-{m[1]}" if m else ""
