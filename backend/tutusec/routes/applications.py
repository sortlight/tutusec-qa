import hashlib
import re
import shutil
from pathlib import PurePath

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .. import models as m
from .. import schemas as sc
from ..config import get_settings
from ..db import db_session
from ..security import TargetError, check_target, client_ip, require_owner
from ..service import audit, delete_application_files, normalise_target, verify_target
from ..uploads import ALLOWED, UploadError, detect
from . import views

router = APIRouter(tags=["Applications"], dependencies=[Depends(require_owner)])


def get_app(app_id: str, db: Session = Depends(db_session)) -> m.Application:
    app = db.get(m.Application, app_id)
    if not app:
        raise HTTPException(404, "That application does not exist")
    return app


@router.get("/applications", response_model=list[sc.ApplicationOut])
def list_applications(db: Session = Depends(db_session)):
    return [views.application(db, a) for a in db.scalars(select(m.Application).order_by(m.Application.created_at.desc()))]


@router.post("/applications", response_model=sc.ApplicationOut, status_code=201)
def create_application(body: sc.ApplicationIn, request: Request, db: Session = Depends(db_session)):
    app = m.Application(name=body.name, description=body.description)
    db.add(app)
    db.flush()
    audit(db, "owner", "application.created", app.id, client_ip(request), name=body.name)
    db.commit()
    return views.application(db, app, True)


@router.get("/applications/{app_id}", response_model=sc.ApplicationOut)
def read_application(app: m.Application = Depends(get_app), db: Session = Depends(db_session)):
    return views.application(db, app, True)


@router.patch("/applications/{app_id}", response_model=sc.ApplicationOut)
def update_application(body: sc.ApplicationIn, app: m.Application = Depends(get_app), db: Session = Depends(db_session)):
    app.name, app.description = body.name, body.description
    db.commit()
    return views.application(db, app, True)


@router.delete("/applications/{app_id}", status_code=204, summary="Delete an application with its uploads, results and screenshots")
def delete_application(request: Request, app: m.Application = Depends(get_app), db: Session = Depends(db_session)):
    if any(a.status == "running" for a in app.assessments):
        raise HTTPException(409, "An assessment of this application is running. Cancel it first.")
    delete_application_files(app)
    audit(db, "owner", "application.deleted", app.id, client_ip(request), name=app.name)
    db.delete(app)
    db.commit()


@router.post("/applications/{app_id}/artifacts", response_model=sc.ArtifactOut, status_code=201, summary="Upload a build or source archive as the raw request body",
             openapi_extra={"requestBody": {"required": True, "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
async def upload(request: Request, filename: str = Query(min_length=1, max_length=255), app: m.Application = Depends(get_app), db: Session = Depends(db_session)):
    s = get_settings()
    limit = s.max_upload_mb * 1024 * 1024
    name = re.sub(r"[^\w .()+-]", "_", PurePath(filename.replace("\\", "/")).name).strip(". ") or "upload"
    if not any(name.lower().endswith(ext) for ext in ALLOWED):
        raise HTTPException(415, "Unsupported file type. Upload a .zip, .apk or .ipa file.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise HTTPException(413, f"The file is larger than the {s.max_upload_mb} MB limit")
    if shutil.disk_usage(s.data_dir).free < limit * 2:
        raise HTTPException(507, "The server does not have enough free disk space for an upload")
    art_id, digest, size = m.uid(), hashlib.sha256(), 0
    part = s.artifacts_dir / f"{art_id}.part"
    try:
        with open(part, "xb") as f:
            part.chmod(0o600)
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"The file is larger than the {s.max_upload_mb} MB limit")
                digest.update(chunk)
                await run_in_threadpool(f.write, chunk)
        if not size:
            raise HTTPException(400, "The file is empty")
        try:
            detection = await run_in_threadpool(detect, part, name)
        except UploadError as e:
            audit(db, "owner", "upload.refused", app.id, client_ip(request), reason=str(e)[:200])
            db.commit()
            raise HTTPException(422, str(e)) from e
        part.rename(s.artifacts_dir / art_id)
    finally:
        part.unlink(missing_ok=True)
    art = m.Artifact(id=art_id, application_id=app.id, filename=name, sha256=digest.hexdigest(), size=size, kind=detection["kind"], detection=detection)
    db.add(art)
    audit(db, "owner", "upload.accepted", app.id, client_ip(request), file=name, sha256=art.sha256, size=size)
    db.commit()
    return art


@router.put("/applications/{app_id}/target", response_model=sc.ApplicationOut, summary="Set the live address to test")
def set_target(body: sc.TargetIn, app: m.Application = Depends(get_app), db: Session = Depends(db_session)):
    try:
        url = normalise_target(body.url)
        check_target(url)
    except TargetError as e:
        raise HTTPException(422, str(e)) from e
    app.target_url, app.target_verified_at, app.target_verified_by, app.target_active_allowed = url, None, None, False
    audit(db, "owner", "target.set", app.id, url=url)
    db.commit()
    return views.application(db, app, True)


@router.post("/applications/{app_id}/target/verify", response_model=sc.ApplicationOut, summary="Check for the verification code on the live address")
def verify(app: m.Application = Depends(get_app), db: Session = Depends(db_session)):
    if not app.target_url:
        raise HTTPException(409, "Set a target address first")
    try:
        method = verify_target(app)
    except TargetError as e:
        audit(db, "owner", "target.verification_failed", app.id, url=app.target_url)
        db.commit()
        raise HTTPException(422, str(e)) from e
    app.target_verified_at, app.target_verified_by = m.now(), method
    audit(db, "owner", "target.verified", app.id, url=app.target_url, method=method)
    db.commit()
    return views.application(db, app, True)


@router.put("/applications/{app_id}/target/active", response_model=sc.ApplicationOut, summary="Allow or forbid tests that send attack-style or data-changing requests")
def allow_active(body: sc.ActiveIn, app: m.Application = Depends(get_app), db: Session = Depends(db_session)):
    if body.allowed and not views.target_verified(app):
        raise HTTPException(409, "Verify the target address first")
    app.target_active_allowed = body.allowed
    audit(db, "owner", "target.active_allowed" if body.allowed else "target.active_forbidden", app.id, url=app.target_url)
    db.commit()
    return views.application(db, app, True)


@router.delete("/applications/{app_id}/target", response_model=sc.ApplicationOut)
def clear_target(app: m.Application = Depends(get_app), db: Session = Depends(db_session)):
    app.target_url = app.target_verified_at = app.target_verified_by = None
    app.target_active_allowed = False
    audit(db, "owner", "target.removed", app.id)
    db.commit()
    return views.application(db, app, True)
