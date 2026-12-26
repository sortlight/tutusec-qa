import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas as sc
from ..ai.analyst import summarise
from ..ai.provider import AIError
from ..db import db_session
from ..engines.registry import plan
from ..reports.pdf import build_report
from ..security import client_ip, require_owner, seal
from ..service import audit, delete_assessment_files, target_verified
from . import views

router = APIRouter(tags=["Assessments"], dependencies=[Depends(require_owner)])
FINISHED = ("completed", "completed_with_gaps")


def get_assessment(assessment_id: str, db: Session = Depends(db_session)) -> m.Assessment:
    a = db.get(m.Assessment, assessment_id)
    if not a:
        raise HTTPException(404, "That assessment does not exist")
    return a


def allowed_categories(app: m.Application, art: m.Artifact | None) -> set[str]:
    cats = set(art.detection["categories"]) if art else set()
    if target_verified(app) and (not art or art.kind == "source"):
        cats |= {"security", "functional", "accessibility"}
    return cats


def queue(db: Session, app: m.Application, art: m.Artifact | None, categories: list[str], config: dict, secrets: dict | None = None,
          only: str | None = None, retest: str | None = None) -> m.Assessment:
    if any(a.status in ("queued", "running") for a in app.assessments):
        raise HTTPException(409, "This application already has an assessment in progress")
    kind = art.kind if art else "source"
    runs = [(e, c) for e, c in plan(categories, kind) if only in (None, e)]
    if not art:
        runs = [r for r in runs if r[0] in ("zap", "playwright", "axe")]
    if not runs:
        raise HTTPException(422, "No test applies to this selection")
    a = m.Assessment(application_id=app.id, artifact_id=art.id if art else None, categories=categories, config=config, secrets=seal(secrets), retest_finding_id=retest,
                     runs=[m.EngineRun(engine=e, categories=c, position=i) for i, (e, c) in enumerate(runs)])
    db.add(a)
    db.flush()
    return a


@router.get("/assessments", response_model=list[sc.AssessmentOut])
def list_assessments(application_id: str | None = None, db: Session = Depends(db_session)):
    q = select(m.Assessment).order_by(m.Assessment.created_at.desc()).limit(200)
    return [views.assessment(db, a) for a in db.scalars(q.where(m.Assessment.application_id == application_id) if application_id else q)]


@router.post("/assessments", response_model=sc.AssessmentOut, status_code=201)
def create_assessment(body: sc.AssessmentIn, request: Request, db: Session = Depends(db_session)):
    app = db.get(m.Application, body.application_id)
    if not app:
        raise HTTPException(404, "That application does not exist")
    art = next((x for x in app.artifacts if x.id == body.artifact_id), None)
    if body.artifact_id and not art:
        raise HTTPException(404, "That upload does not belong to this application")
    cfg = body.config
    remote = cfg.test_against == "target" or not art
    if remote and not target_verified(app):
        raise HTTPException(409, "Verify the target address before testing it" if app.target_url else "Upload a file or add a verified target address first")
    if not art:
        cfg.test_against = "target"
    if remote and (cfg.active_scan or cfg.interactive or cfg.api_writes) and not app.target_active_allowed:
        raise HTTPException(409, "Allow active testing for this target before choosing options that send attack-style or data-changing requests")
    if cfg.api_writes and not app.target_active_allowed:
        raise HTTPException(409, "Allow active testing for this target before allowing write requests")
    if bad := set(body.categories) - allowed_categories(app, art):
        raise HTTPException(422, f"These tests do not apply to this upload: {', '.join(sorted(bad))}")
    if cfg.api_spec and (not art or cfg.api_spec not in art.detection.get("api_specs", [])):
        raise HTTPException(422, "The selected API specification is not in the upload")
    secrets = {}
    if body.login:
        secrets["login"] = body.login.model_dump()
    if body.api_auth_header:
        secrets["api_auth_header"] = body.api_auth_header
    a = queue(db, app, art, list(dict.fromkeys(body.categories)), cfg.model_dump(), secrets)
    audit(db, "owner", "assessment.started", a.id, client_ip(request), application=app.id, categories=body.categories, active_scan=cfg.active_scan, target=app.target_url if remote else None)
    db.commit()
    return views.assessment(db, a, True)


@router.get("/assessments/{assessment_id}", response_model=sc.AssessmentOut)
def read_assessment(a: m.Assessment = Depends(get_assessment), db: Session = Depends(db_session)):
    return views.assessment(db, a, True)


@router.post("/assessments/{assessment_id}/cancel", response_model=sc.AssessmentOut)
def cancel(a: m.Assessment = Depends(get_assessment), db: Session = Depends(db_session)):
    if a.status not in ("queued", "running"):
        raise HTTPException(409, "This assessment has already ended")
    a.cancel_requested = True
    if a.status == "queued":
        a.status, a.finished_at, a.secrets = "cancelled", m.now(), None
        for r in a.runs:
            r.status, r.reason = "cancelled", "Cancelled"
    audit(db, "owner", "assessment.cancelled", a.id)
    db.commit()
    return views.assessment(db, a, True)


@router.delete("/assessments/{assessment_id}", status_code=204)
def delete(a: m.Assessment = Depends(get_assessment), db: Session = Depends(db_session)):
    if a.status in ("queued", "running"):
        raise HTTPException(409, "Cancel the assessment before deleting it")
    delete_assessment_files(a.id)
    audit(db, "owner", "assessment.deleted", a.id)
    db.delete(a)
    db.commit()


@router.post("/assessments/{assessment_id}/ai-summary", response_model=sc.AssessmentOut, summary="Ask the AI analyst to summarise finished results")
def ai_summary(a: m.Assessment = Depends(get_assessment), db: Session = Depends(db_session)):
    if a.status not in FINISHED:
        raise HTTPException(409, "The assessment has no finished results to summarise")
    try:
        a.ai_summary = summarise(a)
    except AIError as e:
        raise HTTPException(503, str(e)) from e
    audit(db, "owner", "ai.summary", a.id, model=a.ai_summary["model"])
    db.commit()
    return views.assessment(db, a, True)


@router.get("/assessments/{assessment_id}/report.pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def report(a: m.Assessment = Depends(get_assessment), db: Session = Depends(db_session)):
    if a.status not in FINISHED:
        raise HTTPException(409, "A report is available once the assessment has finished")
    data = build_report(a)
    audit(db, "owner", "report.downloaded", a.id)
    db.commit()
    slug = re.sub(r"[^a-z0-9]+", "-", a.application.name.lower()).strip("-") or "application"
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="tutusec-{slug}-{a.created_at:%Y-%m-%d}.pdf"'})
