"""Isolated runner: serves uploaded, already-built sites and drives Playwright, axe-core and Schemathesis.

Runs in its own container with no internet route, no database access and no secrets other than its own job key.
Each job is a separate process with a time limit, so a hostile page cannot outlive its test.
"""
import hmac
import importlib.metadata
import json
import mimetypes
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

SECRET = os.environ.get("TUTUSEC_RUNNER_SECRET", "")
SITE = Path(os.environ.get("SITE_DIR", tempfile.gettempdir())) / "site"
MAX_BODY = int(os.environ.get("MAX_SITE_MB", "300")) * 1024 * 1024
JOB_LIMIT = int(os.environ.get("JOB_SECONDS", "600"))
HERE = Path(__file__).parent
jobs: dict[str, dict] = {}
lock = threading.Lock()


def load_site(src: Path) -> None:
    shutil.rmtree(SITE, ignore_errors=True)
    SITE.mkdir(parents=True)
    root, total = SITE.resolve(), 0
    with zipfile.ZipFile(src) as zf:
        for i in zf.infolist():
            p = PurePosixPath(i.filename)
            mode = stat.S_IFMT(i.external_attr >> 16)
            if i.is_dir():
                continue
            if p.is_absolute() or ".." in p.parts or "\\" in i.filename or mode not in (0, stat.S_IFREG):
                raise ValueError("unsafe path")
            target = root.joinpath(*p.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(i) as f, open(target, "wb") as out:
                while chunk := f.read(1 << 20):
                    total += len(chunk)
                    if total > MAX_BODY:
                        raise ValueError("site too large")
                    out.write(chunk)


def site_file(url_path: str) -> tuple[Path | None, bool]:
    """Return (file, served_by_app_routing)."""
    clean = unquote(urlsplit(url_path).path).lstrip("/")
    root = SITE.resolve()
    base = (root / clean).resolve()
    if not base.is_relative_to(root):
        return None, False
    for c in (base, base / "index.html", base.with_name(base.name + ".html") if base.name else base):
        if c.is_file():
            return c, False
    index = root / "index.html"
    if not Path(clean).suffix and index.is_file():
        html = index.read_text("utf-8", "replace")
        if re.search(r"<script[^>]+type=[\"']module", html) and re.search(r"<div[^>]+id=[\"'](root|app|__next)", html):
            return index, True
    return None, False


class SiteHandler(BaseHTTPRequestHandler):
    server_version = "TutuSecSite"

    def do_GET(self):
        f, fallback = site_file(self.path)
        body = f.read_bytes() if f else b"Not found"
        self.send_response(200 if f else 404)
        self.send_header("Content-Type", (mimetypes.guess_type(str(f))[0] if f else None) or "text/plain")
        self.send_header("Content-Length", str(len(body)))
        if fallback:
            self.send_header("X-Tutusec-Fallback", "1")
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(body)

    do_HEAD = do_GET

    def log_message(self, *_):
        pass


def run_job(job_id: str, payload: dict) -> None:
    job = jobs[job_id]
    with tempfile.TemporaryDirectory(prefix="job-") as tmp:
        spec = Path(tmp, "job.json")
        spec.write_text(json.dumps(payload))
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "PLAYWRIGHT_BROWSERS_PATH", "CHROMIUM_SANDBOX")} | {"HOME": tmp, "TMPDIR": tmp}
        with open(Path(tmp, "err"), "wb") as err:
            proc = subprocess.Popen([sys.executable, str(HERE / "jobs.py"), str(spec), str(Path(tmp, "result.json"))],
                                    env=env, stdin=subprocess.DEVNULL, stdout=err, stderr=err, start_new_session=True, cwd=tmp)
            job["proc"] = proc
            deadline = time.monotonic() + min(int(payload.get("limit", JOB_LIMIT)), JOB_LIMIT)
            while proc.poll() is None and time.monotonic() < deadline and not job.get("cancel"):
                time.sleep(0.2)
            timed_out = proc.poll() is None and not job.get("cancel")
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
        result = Path(tmp, "result.json")
        if job.get("cancel"):
            job.update(status="cancelled")
        elif timed_out:
            job.update(status="failed", error="The test reached its time limit and was stopped")
        elif proc.returncode == 0 and result.is_file():
            job.update(status="done", result=json.loads(result.read_text()))
        else:
            print(Path(tmp, "err").read_text("utf-8", "replace")[-2000:], file=sys.stderr, flush=True)
            job.update(status="failed", error=job_error(result))
    job.pop("proc", None)
    lock.release()


def job_error(result: Path) -> str:
    try:
        return json.loads(result.read_text())["error"]
    except (OSError, ValueError, KeyError):
        return "The test process stopped unexpectedly"


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "TutuSecRunner"

    def reply(self, status: int, body: dict):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self) -> bool:
        ok = len(SECRET) >= 24 and hmac.compare_digest(self.headers.get("X-Runner-Secret", "").encode(), SECRET.encode())
        if not ok:
            self.close_connection = True
            self.reply(401, {"error": "unauthorised"})
        return ok

    def read(self) -> bytes | None:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            self.close_connection = True
            self.reply(413, {"error": "bad size"})
            return None
        return self.rfile.read(n)

    def do_GET(self):
        if not self.allowed():
            return
        if self.path == "/health":
            return self.reply(200, {"playwright": importlib.metadata.version("playwright"), "schemathesis": importlib.metadata.version("schemathesis"),
                                    "axe": json.loads((HERE / "vendor/version.json").read_text())["axe-core"]})
        if m := re.fullmatch(r"/jobs/([\w-]+)", self.path):
            job = jobs.get(m[1])
            return self.reply(200 if job else 404, {k: v for k, v in (job or {"error": "unknown job"}).items() if k != "proc"})
        self.reply(404, {"error": "not found"})

    def do_PUT(self):
        if not self.allowed() or self.path != "/site":
            return
        body = self.read()
        if body is None:
            return
        with tempfile.NamedTemporaryFile(suffix=".zip") as f:
            f.write(body)
            f.flush()
            try:
                load_site(Path(f.name))
            except (ValueError, zipfile.BadZipFile, OSError) as e:
                shutil.rmtree(SITE, ignore_errors=True)
                return self.reply(400, {"error": f"The site could not be loaded: {type(e).__name__}"})
        self.reply(200, {"ok": True})

    def do_POST(self):
        if not self.allowed():
            return
        body = self.read()
        if body is None:
            return
        if not lock.acquire(blocking=False):
            return self.reply(409, {"error": "The runner is busy"})
        try:
            payload = json.loads(body)
            job_id = str(uuid.uuid4())
            for old in list(jobs)[:-20]:
                jobs.pop(old, None)
            jobs[job_id] = {"status": "running"}
        except ValueError:
            lock.release()
            return self.reply(400, {"error": "bad request"})
        threading.Thread(target=run_job, args=(job_id, payload), daemon=True).start()
        self.reply(202, {"id": job_id})

    def do_DELETE(self):
        if not self.allowed():
            return
        if self.path == "/site":
            shutil.rmtree(SITE, ignore_errors=True)
        elif m := re.fullmatch(r"/jobs/([\w-]+)", self.path):
            if m[1] in jobs:
                jobs[m[1]]["cancel"] = True
        self.reply(200, {"ok": True})

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    if len(SECRET) < 24:
        raise SystemExit("TUTUSEC_RUNNER_SECRET is required")
    host = os.environ.get("BIND", "0.0.0.0")  # noqa: S104 - container-internal network only
    threading.Thread(target=ThreadingHTTPServer((host, 8090), SiteHandler).serve_forever, daemon=True).start()
    ThreadingHTTPServer((host, 8070), ApiHandler).serve_forever()
