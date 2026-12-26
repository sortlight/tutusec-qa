"""Turn rows into response shapes."""
from collections import Counter
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas as sc
from ..engines.registry import ENGINES
from ..service import target_verified

ACTIVE = ("open", "in_progress")


def engine_name(eid: str) -> str:
    return ENGINES[eid].name if eid in ENGINES else eid


def assessment(db: Session, a: m.Assessment, detail: bool = False) -> sc.AssessmentOut:
    rows = db.execute(select(m.Occurrence.result, m.Finding.severity, func.count()).join(m.Finding).where(m.Occurrence.assessment_id == a.id).group_by(m.Occurrence.result, m.Finding.severity)).all()
    counts = {sev: n for res, sev, n in rows if res == "detected"}
    qa = dict(db.execute(select(m.QAResult.status, func.count()).where(m.QAResult.assessment_id == a.id).group_by(m.QAResult.status)).all())
    return sc.AssessmentOut(
        id=a.id, application_id=a.application_id, application_name=a.application.name, artifact=sc.ArtifactOut.model_validate(a.artifact) if a.artifact else None,
        status=a.status, categories=a.categories, config=a.config, retest_finding_id=a.retest_finding_id, error=a.error, cancel_requested=a.cancel_requested,
        created_at=a.created_at, started_at=a.started_at, finished_at=a.finished_at, counts=counts, resolved=sum(n for r, _, n in rows if r == "not_detected"), qa=qa,
        ai_summary=a.ai_summary if detail else None,
        runs=[sc.RunOut(engine_name=engine_name(r.engine), purpose=ENGINES[r.engine].purpose if r.engine in ENGINES else "", **{k: getattr(r, k) for k in (
            "id", "engine", "categories", "status", "reason", "version", "step", "stats", "started_at", "finished_at")}) for r in a.runs])


def target(app: m.Application) -> sc.TargetOut | None:
    if not app.target_url:
        return None
    p = urlsplit(app.target_url)
    return sc.TargetOut(url=app.target_url, verified=target_verified(app), verified_at=app.target_verified_at, verified_by=app.target_verified_by,
                        active_allowed=app.target_active_allowed, token=app.target_token, file_url=f"{p.scheme}://{p.netloc}/.well-known/tutusec-verification.txt")


def application(db: Session, app: m.Application, detail: bool = False) -> sc.ApplicationOut:
    counts = Counter(dict(db.execute(select(m.Finding.severity, func.count()).where(m.Finding.application_id == app.id, m.Finding.status.in_(ACTIVE)).group_by(m.Finding.severity)).all()))
    det = app.artifacts[0].detection if app.artifacts else {}
    return sc.ApplicationOut(id=app.id, name=app.name, description=app.description, created_at=app.created_at, technologies=det.get("technologies") or list(det.get("languages", {}))[:3],
                             type=det.get("type"), open_counts=counts, assessments=len(app.assessments), last_assessment=assessment(db, app.assessments[0]) if app.assessments else None,
                             target=target(app), artifacts=[sc.ArtifactOut.model_validate(x) for x in app.artifacts] if detail else [])


def finding(f: m.Finding) -> dict:
    keys = [k for k in sc.FindingOut.model_fields if k not in ("application_name", "engine_name")]
    return {k: getattr(f, k) for k in keys} | {"application_name": f.application.name, "engine_name": engine_name(f.engine)}


def finding_detail(f: m.Finding) -> sc.FindingDetail:
    seen = sorted(({"id": o.assessment_id, "result": o.result, "at": o.assessment.created_at} for o in f.occurrences), key=lambda x: x["at"], reverse=True)
    extra = {k: getattr(f, k) for k in ("description", "evidence", "impact", "business_impact", "remediation", "references", "ai_analysis")}
    return sc.FindingDetail(**finding(f), **extra, events=[sc.EventOut.model_validate(e) for e in reversed(f.events)], assessments=seen)
