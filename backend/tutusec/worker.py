"""Background worker: claims queued assessments and runs their engines one at a time.

    python -m tutusec.worker
"""
import logging
import shutil
import signal
import threading
import time
from datetime import timedelta

from sqlalchemy import select, update

from . import models as m
from .config import get_settings
from .db import new_session
from .engines.base import Cancelled, Context, EngineError
from .engines.registry import ENGINES
from .security import TargetError, check_target, unseal
from .service import audit, engine_enabled, store_result, target_verified
from .uploads import UploadError, extract

log = logging.getLogger("tutusec.worker")
STALE = timedelta(seconds=120)
stop = threading.Event()


def probe_engines() -> dict:
    out = {}
    for e in ENGINES.values():
        try:
            ok, info = e.probe()
        except Exception:  # a broken probe means unavailable, never available
            log.exception("probe failed for %s", e.id)
            ok, info = False, "The availability check failed"
        out[e.id] = {"available": ok, "info": info}
    return out


def beat(current: dict) -> None:
    """Publish liveness and engine availability so the UI only claims what is really there."""
    last_probe, engines = 0.0, {}
    while not stop.is_set():
        try:
            if time.monotonic() - last_probe > 45:
                engines, last_probe = probe_engines(), time.monotonic()
            with new_session() as db:
                row = db.get(m.KV, "worker") or m.KV(key="worker")
                row.value, row.updated_at = {"engines": engines}, m.now()
                db.add(row)
                if current.get("id"):
                    db.execute(update(m.Assessment).where(m.Assessment.id == current["id"]).values(heartbeat_at=m.now()))
                db.commit()
        except Exception:
            log.exception("heartbeat failed")
        stop.wait(10)


def recover_stale() -> None:
    """An assessment whose worker died is reported as failed, never left running or marked complete."""
    with new_session() as db:
        for a in db.scalars(select(m.Assessment).where(m.Assessment.status == "running")):
            if not a.heartbeat_at or m.now() - a.heartbeat_at > STALE:
                a.status, a.error, a.finished_at, a.secrets = "failed", "The worker stopped before the assessment finished. Start it again.", m.now(), None
                for r in a.runs:
                    if r.status in ("pending", "running"):
                        r.status, r.reason, r.finished_at = "failed", "Interrupted when the worker stopped", m.now()
        db.commit()


def claim() -> str | None:
    with new_session() as db:
        a = db.scalars(select(m.Assessment).where(m.Assessment.status == "queued").order_by(m.Assessment.created_at).limit(1).with_for_update(skip_locked=True)).first()
        if not a:
            return None
        a.status, a.started_at, a.heartbeat_at = "running", m.now(), m.now()
        db.commit()
        return a.id


def final_status(a: m.Assessment) -> str:
    done = [r for r in a.runs if r.status == "completed"]
    if not done:
        return "failed"
    covered = {c for r in done for c in r.categories}
    gaps = any(r.status in ("failed", "unavailable") or r.stats.get("partial") for r in a.runs)
    return "completed_with_gaps" if gaps or set(a.categories) - covered else "completed"


def process(assessment_id: str) -> None:
    s = get_settings()
    work = s.work_dir / assessment_id
    with new_session() as db:
        a = db.get(m.Assessment, assessment_id)

        def cancelled() -> bool:
            if stop.is_set():
                return True
            with new_session() as d2:
                return bool(d2.scalar(select(m.Assessment.cancel_requested).where(m.Assessment.id == assessment_id)))

        last = [0.0, False]

        def cancelled_cached() -> bool:
            if time.monotonic() - last[0] > 1.5:
                last[0], last[1] = time.monotonic(), cancelled()
            return last[1]

        try:
            app = a.application
            ctx = Context(detection=a.artifact.detection if a.artifact else {"kind": "source"}, config=a.config, secrets=unseal(a.secrets), cancelled=cancelled_cached)
            if a.artifact:
                ctx.artifact_path, ctx.artifact_name = s.artifacts_dir / a.artifact.id, a.artifact.filename
                if a.artifact.kind == "source":
                    ctx.workdir = work
                    extract(ctx.artifact_path, work)
            target_problem = None
            if app.target_url:
                # Authorisation is checked again here: it may have lapsed or the name may now point elsewhere.
                try:
                    if not target_verified(app):
                        raise TargetError("The target address is not verified")
                    check_target(app.target_url)
                    ctx.target_url, ctx.active_allowed = app.target_url, app.target_active_allowed
                except TargetError as e:
                    target_problem = str(e)
            for run in a.runs:
                if cancelled():
                    raise Cancelled
                run_engine(db, a, run, ctx, target_problem)
            a.status = final_status(a)
            if a.status == "failed":
                a.error = "None of the selected tests could be completed. See the reason next to each test."
        except Cancelled:
            db.rollback()
            db.refresh(a)
            a.status = "cancelled"
            if stop.is_set():
                a.status, a.error = "failed", "The worker was shut down before the assessment finished. Start it again."
        except (UploadError, OSError) as e:
            db.rollback()
            db.refresh(a)
            a.status, a.error = "failed", str(e) if isinstance(e, UploadError) else "The uploaded file could not be read from storage"
        except Exception:
            log.exception("assessment %s failed", assessment_id)
            db.rollback()
            db.refresh(a)
            a.status, a.error = "failed", "An internal error stopped the assessment. The worker log has the details."
        finally:
            shutil.rmtree(work, ignore_errors=True)
        for r in a.runs:
            if r.status in ("pending", "running"):
                r.status, r.finished_at = "cancelled" if a.status == "cancelled" else "failed", m.now()
                r.reason = r.reason or ("Cancelled" if a.status == "cancelled" else "Not run, because the assessment stopped")
        a.finished_at, a.secrets = m.now(), None
        audit(db, "worker", "assessment.finished", assessment_id, status=a.status)
        db.commit()


def run_engine(db, a: m.Assessment, run: m.EngineRun, ctx: Context, target_problem: str | None) -> None:
    engine = ENGINES[run.engine]

    def finish(status: str, reason: str | None = None):
        run.status, run.reason, run.finished_at, run.step = status, reason, m.now(), None
        db.commit()

    run.started_at = m.now()
    if not engine_enabled(db, engine.id):
        return finish("unavailable", "Turned off in Settings")
    if why := engine.not_applicable(ctx):
        return finish("skipped", f"{why}. {target_problem}." if target_problem and "target" in why else why)
    ok, info = engine.probe()
    if not ok:
        return finish("unavailable", f"{info.rstrip('.')}. {engine.setup_hint}")
    run.status, run.version = "running", info[:120]
    db.commit()

    def step(text: str):
        run.step = text
        db.commit()

    ctx.step = step
    try:
        result = engine.run(ctx)
        counts = store_result(db, a, run, result)
        run.stats = result.stats | {"findings": len(result.findings), "partial": result.partial} | counts
        finish("completed", result.caveat)
    except Cancelled:
        raise
    except EngineError as e:
        db.rollback()
        finish("failed", str(e))
    except Exception:
        log.exception("engine %s failed", engine.id)
        db.rollback()
        finish("failed", "The result could not be processed. The worker log has the details.")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    s = get_settings()
    s.require_secrets()
    s.ensure_dirs()
    for leftover in s.work_dir.iterdir():
        if leftover.is_dir():
            shutil.rmtree(leftover, ignore_errors=True)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    current: dict = {}
    threading.Thread(target=beat, args=(current,), daemon=True).start()
    log.info("worker ready")
    while not stop.is_set():
        try:
            recover_stale()
            if job := claim():
                current["id"] = job
                log.info("assessment %s started", job)
                process(job)
                current.pop("id", None)
                continue
        except Exception:
            log.exception("worker loop error")
            current.pop("id", None)
        stop.wait(1.5)


if __name__ == "__main__":
    main()
