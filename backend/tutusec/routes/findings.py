from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas as sc
from ..ai.analyst import analyse_finding
from ..ai.provider import AIError
from ..config import get_settings
from ..db import db_session
from ..engines.base import SEVERITIES
from ..engines.registry import ENGINES
from ..security import require_owner
from ..service import audit
from . import views
from .assessments import queue

router = APIRouter(tags=["Findings"], dependencies=[Depends(require_owner)])
LABEL = {"open": "Open", "in_progress": "In progress", "fixed": "Fixed", "accepted_risk": "Accepted risk", "false_positive": "False positive"}


def get_finding(finding_id: str, db: Session = Depends(db_session)) -> m.Finding:
    f = db.get(m.Finding, finding_id)
    if not f:
        raise HTTPException(404, "That finding does not exist")
    return f


@router.get("/findings", response_model=sc.FindingPage)
def list_findings(severity: list[sc.Severity] = Query([]), status: list[sc.FindingStatus] = Query([]), application_id: str | None = None, assessment_id: str | None = None,
                  engine: str | None = None, q: str | None = Query(None, max_length=100), offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), db: Session = Depends(db_session)):
    stmt = select(m.Finding)
    if severity:
        stmt = stmt.where(m.Finding.severity.in_(severity))
    if status:
        stmt = stmt.where(m.Finding.status.in_(status))
    if application_id:
        stmt = stmt.where(m.Finding.application_id == application_id)
    if engine:
        stmt = stmt.where(m.Finding.engine == engine)
    if assessment_id:
        stmt = stmt.where(m.Finding.id.in_(select(m.Occurrence.finding_id).where(m.Occurrence.assessment_id == assessment_id)))
    if q:
        stmt = stmt.where(or_(*(c.icontains(q, autoescape=True) for c in (m.Finding.title, m.Finding.location, m.Finding.component, m.Finding.rule_id))))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    order = case({s: i for i, s in enumerate(SEVERITIES)}, value=m.Finding.severity)
    rows = db.scalars(stmt.order_by(order, m.Finding.detected_at.desc(), m.Finding.id).offset(offset).limit(limit))
    return {"items": [views.finding(f) for f in rows], "total": total}


@router.get("/findings/summary", summary="Unresolved findings by severity, with the change over the last seven days")
def summary(application_id: str | None = None, db: Session = Depends(db_session)):
    since = m.now() - timedelta(days=7)

    def by_severity(*where, extra=()):
        stmt = select(m.Finding.severity, *extra, func.count()).where(*where).group_by(m.Finding.severity, *extra)
        return db.execute(stmt.where(m.Finding.application_id == application_id) if application_id else stmt).all()

    out = {s: {"open": 0, "in_progress": 0, "found": 0, "fixed": 0} for s in SEVERITIES}
    for sev, status, n in by_severity(m.Finding.status.in_(views.ACTIVE), extra=(m.Finding.status,)):
        out[sev][status] = n
    for sev, n in by_severity(m.Finding.detected_at >= since):
        out[sev]["found"] = n
    for sev, n in by_severity(m.Finding.status == "fixed", m.Finding.resolved_at >= since):
        out[sev]["fixed"] = n
    return out


@router.get("/findings/{finding_id}", response_model=sc.FindingDetail)
def read_finding(f: m.Finding = Depends(get_finding)):
    return views.finding_detail(f)


@router.patch("/findings/{finding_id}", response_model=sc.FindingDetail, summary="Change the remediation status")
def update_finding(body: sc.FindingPatch, f: m.Finding = Depends(get_finding), db: Session = Depends(db_session)):
    if body.status != f.status or body.note:
        detail = f"{LABEL[f.status]} to {LABEL[body.status]}" if body.status != f.status else "Note added"
        f.events.append(m.FindingEvent(kind="status", detail=detail + (f". {body.note}" if body.note else "")))
        f.status, f.resolved_at = body.status, m.now() if body.status == "fixed" else None
        audit(db, "owner", "finding.updated", f.id, status=body.status)
        db.commit()
    return views.finding_detail(f)


@router.post("/findings/{finding_id}/analyse", response_model=sc.FindingDetail, summary="Ask the AI analyst to explain this finding")
def analyse(f: m.Finding = Depends(get_finding), db: Session = Depends(db_session)):
    try:
        f.ai_analysis = analyse_finding(f)
    except AIError as e:
        raise HTTPException(503, str(e)) from e
    audit(db, "owner", "ai.analysis", f.id, model=f.ai_analysis["model"])
    db.commit()
    return views.finding_detail(f)


@router.post("/findings/{finding_id}/retest", response_model=sc.AssessmentOut, status_code=201, summary="Run only the engine that reported this finding")
def retest(body: sc.RetestIn, f: m.Finding = Depends(get_finding), db: Session = Depends(db_session)):
    app = f.application
    source = db.scalars(select(m.Assessment).join(m.Occurrence).where(m.Occurrence.finding_id == f.id, m.Occurrence.result == "detected").order_by(m.Assessment.created_at.desc()).limit(1)).first()
    if not source:
        raise HTTPException(409, "The assessment that reported this finding was deleted, so its settings are not available. Start a new assessment.")
    art = None
    if source.artifact_id or body.artifact_id:
        art = next((x for x in app.artifacts if not body.artifact_id or x.id == body.artifact_id), None)
        if not art:
            raise HTTPException(409, "No upload is available to test. Upload a file first.")
    cfg = dict(source.config)
    if (cfg.get("active_scan") or cfg.get("api_writes") or cfg.get("interactive")) and cfg.get("test_against") == "target" and not app.target_active_allowed:
        raise HTTPException(409, "This finding came from active testing, which is no longer allowed for the target. Allow it to retest.")
    a = queue(db, app, art, [c for c in source.categories if c in ENGINES[f.engine].categories], cfg, only=f.engine, retest=f.id)
    f.events.append(m.FindingEvent(kind="retest", detail="Retest started"))
    audit(db, "owner", "finding.retest", f.id, assessment=a.id)
    db.commit()
    return views.assessment(db, a, True)


@router.get("/qa-results", response_model=list[sc.QAOut])
def qa_results(assessment_id: str | None = None, application_id: str | None = None, category: str | None = None, latest: bool = False, db: Session = Depends(db_session)):
    stmt = select(m.QAResult, m.Assessment).join(m.Assessment, m.QAResult.assessment_id == m.Assessment.id)
    if assessment_id:
        stmt = stmt.where(m.QAResult.assessment_id == assessment_id)
    if application_id:
        stmt = stmt.where(m.Assessment.application_id == application_id)
    if category:
        stmt = stmt.where(m.QAResult.category == category)
    rows = db.execute(stmt.order_by(m.Assessment.created_at.desc(), m.QAResult.created_at).limit(2000)).all()
    if latest:  # only the newest run of each category for each application
        newest: dict[tuple, str] = {}
        for q, a in rows:
            newest.setdefault((a.application_id, q.category), a.id)
        rows = [(q, a) for q, a in rows if newest[(a.application_id, q.category)] == a.id]
    keys = [k for k in sc.QAOut.model_fields if k not in ("application_id", "application_name", "has_screenshot")]
    return [sc.QAOut(application_id=a.application_id, application_name=a.application.name, has_screenshot=bool(q.screenshot), **{k: getattr(q, k) for k in keys}) for q, a in rows]


@router.get("/qa-results/{result_id}/screenshot", response_class=FileResponse)
def screenshot(result_id: str, db: Session = Depends(db_session)):
    q = db.get(m.QAResult, result_id)
    path = get_settings().evidence_dir / q.assessment_id / q.screenshot if q and q.screenshot else None
    if not path or not path.is_file():
        raise HTTPException(404, "No screenshot is stored for this result")
    return FileResponse(path, media_type="image/png")
