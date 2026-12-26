"""Domain rules shared by the API and the worker."""
import http.client
import re
import shutil
import socket
import ssl
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .config import get_settings
from .engines.base import EngineResult, fingerprint
from .engines.guidance import background
from .engines.registry import ENGINES
from .security import TargetError, check_target, is_public_ip, split_target

VERIFIED_FOR = timedelta(days=30)
WORKER_STALE = timedelta(seconds=60)


def audit(db: Session, actor: str, action: str, subject: str = "", client: str = "", **detail) -> None:
    db.add(m.AuditLog(actor=actor, action=action, subject=subject[:300], client=client, detail=detail))


def target_verified(app: m.Application) -> bool:
    return bool(app.target_url and app.target_verified_at and m.now() - app.target_verified_at < VERIFIED_FOR)


def fetch_pinned(url: str, limit: int = 200_000) -> tuple[int, str]:
    """GET one page without following redirects, connecting only to an address that passed the scope check."""
    scope = check_target(url)
    parts = urlsplit(url)
    infos = socket.getaddrinfo(scope["host"], scope["port"], type=socket.SOCK_STREAM)
    ip = infos[0][4][0]
    if not scope["private"] and not is_public_ip(ip):
        raise TargetError("The address changed to a private network during the check")
    sock = socket.create_connection((ip, scope["port"]), timeout=10)
    try:
        if parts.scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=scope["host"])
        conn = http.client.HTTPConnection(scope["host"], scope["port"], timeout=10)
        conn.sock = sock
        conn.request("GET", (parts.path or "/") + (f"?{parts.query}" if parts.query else ""), headers={"Host": parts.netloc, "User-Agent": "TutuSecQA-Verification/1.0", "Connection": "close"})
        res = conn.getresponse()
        return res.status, res.read(limit).decode("utf-8", "replace")
    finally:
        sock.close()


def verify_target(app: m.Application) -> str:
    """Prove control of the target. Returns the method used or raises TargetError."""
    scope = check_target(app.target_url)
    if scope["private"]:
        return "operator allowlist"
    p = urlsplit(app.target_url)
    try:
        status, body = fetch_pinned(f"{p.scheme}://{p.netloc}/.well-known/tutusec-verification.txt")
        if status == 200 and body.strip() == app.target_token:
            return "verification file"
        status, body = fetch_pinned(app.target_url)
        for tag in re.findall(r"<meta\s[^>]*>", body, re.I):
            if re.search(r"name=[\"']?tutusec-verification\b", tag, re.I) and re.search(rf"content=[\"']?{re.escape(app.target_token)}\b", tag, re.I):
                return "meta tag"
    except (OSError, http.client.HTTPException) as e:
        raise TargetError("The site could not be reached to check for the verification code") from e
    raise TargetError("The verification code was not found. Check that the file or tag is live, then try again.")


def normalise_target(url: str) -> str:
    split_target(url)
    p = urlsplit(url.strip())
    return f"{p.scheme}://{p.netloc.lower()}{p.path or '/'}"


def store_result(db: Session, assessment: m.Assessment, run: m.EngineRun, result: EngineResult) -> dict:
    """Merge one engine's result into the application's findings and record what this assessment proved."""
    now, seen, counts = m.now(), set(), {"new": 0, "recurring": 0, "reopened": 0, "resolved": 0}
    existing = {f.fingerprint: f for f in db.scalars(select(m.Finding).where(
        m.Finding.application_id == assessment.application_id, m.Finding.engine == run.engine))}
    for d in result.findings:
        fp = fingerprint(run.engine, d.key)
        if fp in seen:
            continue
        seen.add(fp)
        impact, business = background(d.cwe)
        f = existing.get(fp)
        fields = dict(scope=d.scope, rule_id=d.rule_id, category=d.category, title=d.title, severity=d.severity, confidence=d.confidence,
                      classification=d.classification, component=(d.component or "")[:300] or None, location=(d.location or "")[:1000] or None, line=d.line,
                      description=d.description, evidence=d.evidence, impact=d.impact or impact, business_impact=business, remediation=d.remediation, references=d.references)
        if f is None:
            f = m.Finding(application_id=assessment.application_id, fingerprint=fp, engine=run.engine, detected_at=now, **fields)
            f.events.append(m.FindingEvent(kind="detected", detail=f"First detected by {ENGINES[run.engine].name}"))
            db.add(f)
            counts["new"] += 1
        else:
            if f.evidence != d.evidence or f.severity != d.severity:
                f.ai_analysis = None  # the explanation no longer matches what the scanner reported
            for k, v in fields.items():
                setattr(f, k, v)
            counts["recurring"] += 1
            if f.status == "fixed":
                f.status, f.resolved_at = "open", None
                f.events.append(m.FindingEvent(kind="reopened", detail="Marked as fixed, but the scanner detected it again"))
                counts["reopened"] += 1
        f.last_checked_at, f.last_check = now, "detected"
        db.flush()
        db.add(m.Occurrence(finding_id=f.id, assessment_id=assessment.id, result="detected", line=d.line, evidence=d.evidence))
    for fp, f in existing.items():
        if fp in seen or f.scope not in result.covers or f.location in result.uncovered_paths:
            continue
        if f.last_check == "not_detected" and f.status not in ("open", "in_progress"):
            continue
        f.last_checked_at, f.last_check = now, "not_detected"
        db.add(m.Occurrence(finding_id=f.id, assessment_id=assessment.id, result="not_detected"))
        if f.status in ("open", "in_progress", "fixed"):
            f.status, f.resolved_at = "fixed", now
            f.events.append(m.FindingEvent(kind="verified_fixed", detail="The same check ran again and no longer detects this"))
            counts["resolved"] += 1
    s = get_settings()
    for q in result.qa:
        row = m.QAResult(assessment_id=assessment.id, engine=run.engine, category=q.category, name=q.name[:300], status=q.status, severity=q.severity,
                         detail=q.detail, remediation=q.remediation, url=(q.url or "")[:1000] or None, help_url=(q.help_url or "")[:500] or None)
        if q.screenshot:
            row.id = m.uid()
            folder = s.evidence_dir / assessment.id
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            (folder / f"{row.id}.png").write_bytes(q.screenshot)
            row.screenshot = f"{row.id}.png"
        db.add(row)
    return counts


def delete_assessment_files(assessment_id: str) -> None:
    shutil.rmtree(get_settings().evidence_dir / assessment_id, ignore_errors=True)


def delete_application_files(app: m.Application) -> None:
    for a in app.artifacts:
        (get_settings().artifacts_dir / a.id).unlink(missing_ok=True)
    for a in app.assessments:
        delete_assessment_files(a.id)


def worker_state(db: Session) -> tuple[bool, dict]:
    row = db.get(m.KV, "worker")
    return bool(row and m.now() - row.updated_at < WORKER_STALE), (row.value if row else {})


def engine_enabled(db: Session, engine: str) -> bool:
    row = db.get(m.KV, f"engine.{engine}")
    return row is None or row.value.get("enabled", True)
