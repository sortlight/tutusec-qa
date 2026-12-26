import hmac

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import __version__
from .. import models as m
from .. import schemas as sc
from ..ai.provider import status as ai_status
from ..config import get_settings
from ..db import db_session
from ..engines.registry import CATEGORIES, ENGINES
from ..security import client_ip, issue_session, require_owner, throttle
from ..service import audit, delete_application_files, engine_enabled, worker_state
from . import views

router = APIRouter(tags=["System"])


@router.get("/health", summary="Liveness check. The only route besides sign-in that needs no credential.")
def health(db: Session = Depends(db_session)):
    db.execute(select(1))
    return {"service": "tutusec-qa", "status": "ok", "version": __version__}


@router.post("/session", response_model=sc.SessionOut, summary="Exchange the access token for a time-limited session")
def sign_in(body: sc.SessionIn, request: Request, db: Session = Depends(db_session)):
    ip = client_ip(request)
    throttle.check(ip)
    if not hmac.compare_digest(body.access_token.encode(), get_settings().access_token.encode()):
        throttle.fail(ip)
        audit(db, "anonymous", "session.refused", client=ip)
        db.commit()
        raise HTTPException(401, "That access token is not correct")
    token, exp = issue_session()
    audit(db, "owner", "session.started", client=ip)
    db.commit()
    return sc.SessionOut(token=token, expires_at=exp)


@router.get("/status", dependencies=[Depends(require_owner)], summary="Worker, engine, AI and limit status")
def system_status(db: Session = Depends(db_session)):
    online, state = worker_state(db)
    probes = state.get("engines", {})
    engines = []
    for e in ENGINES.values():
        p = probes.get(e.id, {})
        ok = online and p.get("available", False)
        engines.append({"id": e.id, "name": e.name, "purpose": e.purpose, "categories": sorted(e.categories), "kinds": sorted(e.kinds), "enabled": engine_enabled(db, e.id), "available": ok,
                        "info": p.get("info", "Not checked yet") if online else "The worker is offline", "setup_hint": "" if ok else e.setup_hint})
    s = get_settings()
    return {"version": __version__, "worker_online": online, "engines": engines, "categories": CATEGORIES, "ai": ai_status(),
            "limits": {"upload_mb": s.max_upload_mb, "extracted_mb": s.max_extracted_mb, "files": s.max_entries}}


@router.put("/engines/{engine_id}", summary="Turn an engine on or off")
def toggle_engine(engine_id: str, body: sc.EnabledIn, db: Session = Depends(db_session), who: str = Depends(require_owner)):
    if engine_id not in ENGINES:
        raise HTTPException(404, "Unknown engine")
    row = db.get(m.KV, f"engine.{engine_id}") or m.KV(key=f"engine.{engine_id}")
    row.value = {"enabled": body.enabled}
    db.add(row)
    audit(db, who, "engine.enabled" if body.enabled else "engine.disabled", engine_id)
    db.commit()
    return {"id": engine_id, "enabled": body.enabled}


@router.get("/overview", dependencies=[Depends(require_owner)], summary="Dashboard figures, computed from stored results")
def overview(db: Session = Depends(db_session)):
    finished = ("completed", "completed_with_gaps")
    sev = dict(db.execute(select(m.Finding.severity, func.count()).where(m.Finding.status.in_(views.ACTIVE)).group_by(m.Finding.severity)).all())
    recent = db.scalars(select(m.Assessment).order_by(m.Assessment.created_at.desc()).limit(6)).all()
    past = db.scalars(select(m.Assessment).where(m.Assessment.status.in_(finished)).order_by(m.Assessment.created_at.desc()).limit(14)).all()
    top = db.scalars(select(m.Finding).where(m.Finding.status.in_(views.ACTIVE), m.Finding.severity.in_(("critical", "high"))).limit(200)).all()
    top.sort(key=lambda f: (f.severity != "critical", f.classification != "confirmed", -f.detected_at.timestamp()))
    return {
        "applications": db.scalar(select(func.count()).select_from(m.Application)),
        "applications_tested": db.scalar(select(func.count(func.distinct(m.Assessment.application_id))).where(m.Assessment.status.in_(finished))),
        "assessments_completed": db.scalar(select(func.count()).select_from(m.Assessment).where(m.Assessment.status.in_(finished))),
        "open_by_severity": sev,
        "resolved": db.scalar(select(func.count()).select_from(m.Finding).where(m.Finding.status == "fixed")),
        "recent": [views.assessment(db, a) for a in recent],
        "history": [{"id": a.id, "application": a.application.name, "at": a.created_at, "counts": views.assessment(db, a).counts} for a in reversed(past)],
        "attention": [views.finding(f) for f in top[:5]],
    }


@router.get("/audit", dependencies=[Depends(require_owner)], summary="Recent audit events")
def audit_events(limit: int = 50, db: Session = Depends(db_session)):
    rows = db.scalars(select(m.AuditLog).order_by(m.AuditLog.id.desc()).limit(max(1, min(limit, 200))))
    return [{"id": r.id, "at": r.at, "actor": r.actor, "action": r.action, "subject": r.subject, "client": r.client, "detail": r.detail} for r in rows]


@router.post("/data/delete-all", summary="Delete every application, upload, finding and screenshot")
def delete_all(body: sc.ConfirmIn, db: Session = Depends(db_session), who: str = Depends(require_owner)):
    if db.scalar(select(func.count()).select_from(m.Assessment).where(m.Assessment.status == "running")):
        raise HTTPException(409, "An assessment is running. Cancel it first.")
    apps = db.scalars(select(m.Application)).all()
    for a in apps:
        delete_application_files(a)
        db.delete(a)
    audit(db, who, "data.deleted_all", applications=len(apps))
    db.commit()
    return {"deleted": len(apps)}
