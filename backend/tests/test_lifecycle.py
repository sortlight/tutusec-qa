"""What a rerun may claim: fixed only when the same check ran again and found nothing."""
from datetime import timedelta

import pytest

from tutusec import models as m
from tutusec import worker
from tutusec.engines.base import EngineError, EngineResult, FindingData, QAData
from tutusec.engines.registry import ENGINES
from tutusec.security import seal
from tutusec.service import store_result


def found(key="k", **kw):
    return FindingData(**{"rule_id": "r", "title": "SQL injection", "severity": "high", "confidence": "high", "classification": "potential", "category": "source", "description": "d", "evidence": "e",
                          "remediation": "fix", "key": key, "scope": "s", "location": "a.js"} | kw)


def test_repeat_scan_does_not_duplicate_and_fix_is_verified(seeded):
    db, app, new = seeded
    store_result(db, *new(), EngineResult(findings=[found()], covers={"s"}))
    a2 = new()
    assert store_result(db, *a2, EngineResult(findings=[found(line=9)], covers={"s"}))["recurring"] == 1
    db.flush()
    f = db.query(m.Finding).one()
    assert f.line == 9 and f.status == "open"
    assert store_result(db, *new(), EngineResult(covers={"s"}))["resolved"] == 1
    assert f.status == "fixed" and f.resolved_at and f.last_check == "not_detected"
    assert store_result(db, *new(), EngineResult(findings=[found()], covers={"s"}))["reopened"] == 1
    assert f.status == "open" and f.resolved_at is None


@pytest.mark.parametrize("clean", [EngineResult(), EngineResult(covers={"other"}), EngineResult(covers={"s"}, uncovered_paths={"a.js"})])
def test_incomplete_check_proves_nothing(seeded, clean):
    db, app, new = seeded
    store_result(db, *new(), EngineResult(findings=[found()], covers={"s"}))
    store_result(db, *new(), clean)
    db.flush()
    f = db.query(m.Finding).one()
    assert f.status == "open" and f.last_check == "detected"


@pytest.mark.parametrize("status", ["accepted_risk", "false_positive"])
def test_owner_decisions_survive_a_rescan(seeded, status):
    db, app, new = seeded
    store_result(db, *new(), EngineResult(findings=[found()], covers={"s"}))
    db.flush()
    f = db.query(m.Finding).one()
    f.status = status
    store_result(db, *new(), EngineResult(findings=[found()], covers={"s"}))
    store_result(db, *new(), EngineResult(covers={"s"}))
    assert f.status == status


def queue(db, engines, tmp_path, archive):
    from tutusec.config import get_settings
    from tutusec.uploads import detect
    p = archive({"a.js": "1", "package-lock.json": "{}"})
    app = m.Application(name="x")
    db.add(app)
    db.flush()
    art = m.Artifact(application_id=app.id, filename="a.zip", sha256="0", size=1, kind="source", detection=detect(p, "a.zip"))
    db.add(art)
    db.flush()
    (get_settings().artifacts_dir / art.id).write_bytes(p.read_bytes())
    a = m.Assessment(application_id=app.id, artifact_id=art.id, categories=["source", "dependencies"], config={}, secrets=seal({"api_auth_header": "x"}),
                     runs=[m.EngineRun(engine=e, categories=c, position=i) for i, (e, c) in enumerate(engines)])
    db.add(a)
    db.commit()
    return a


def stub(monkeypatch, engine, run, ok=True):
    e = ENGINES[engine]
    monkeypatch.setattr(e, "probe", lambda: (ok, "1.0" if ok else "not installed"), raising=False)
    monkeypatch.setattr(e, "not_applicable", lambda ctx: None, raising=False)
    monkeypatch.setattr(e, "run", run, raising=False)


BOTH = [("semgrep", ["source"]), ("osv", ["dependencies"])]


def done(db, a):
    assert worker.claim() == a.id
    worker.process(a.id)
    db.expire_all()
    return db.get(m.Assessment, a.id)


def test_one_failing_engine_does_not_hide_the_rest(db, tmp_path, archive, monkeypatch):
    def broken(ctx):
        raise EngineError("OSV could not run")
    stub(monkeypatch, "semgrep", lambda ctx: EngineResult(findings=[found()], qa=[QAData("functional", "Page loads", "passed")], covers={"s"}))
    stub(monkeypatch, "osv", broken)
    a = done(db, queue(db, BOTH, tmp_path, archive))
    assert a.status == "completed_with_gaps" and [(r.status, r.reason) for r in a.runs] == [("completed", None), ("failed", "OSV could not run")]
    assert a.secrets is None, "sign-in details must be erased when the assessment ends"
    assert not list(worker.get_settings().work_dir.iterdir()), "the working copy must be deleted"


def test_all_engines_missing_is_a_failure(db, tmp_path, archive, monkeypatch):
    for e in ("semgrep", "osv"):
        stub(monkeypatch, e, lambda ctx: EngineResult(), ok=False)
    a = done(db, queue(db, BOTH, tmp_path, archive))
    assert a.status == "failed" and {r.status for r in a.runs} == {"unavailable"} and a.error


def test_unexpected_crash_shows_no_internals(db, tmp_path, archive, monkeypatch):
    def crash(ctx):
        raise KeyError("/secret/path")
    stub(monkeypatch, "semgrep", crash)
    stub(monkeypatch, "osv", lambda ctx: EngineResult())
    a = done(db, queue(db, BOTH, tmp_path, archive))
    assert a.runs[0].status == "failed" and "secret" not in a.runs[0].reason


def test_cancel_stops_remaining_engines(db, tmp_path, archive, monkeypatch):
    def cancel_midway(ctx):
        from tutusec.db import new_session
        with new_session() as d2:
            d2.query(m.Assessment).update({"cancel_requested": True})
            d2.commit()
        return EngineResult()
    stub(monkeypatch, "semgrep", cancel_midway)
    stub(monkeypatch, "osv", lambda ctx: EngineResult())
    a = done(db, queue(db, BOTH, tmp_path, archive))
    assert a.status == "cancelled" and a.runs[1].status == "cancelled"


def test_dead_worker_is_reported(db, tmp_path, archive):
    a = queue(db, BOTH, tmp_path, archive)
    worker.claim()
    db.expire_all()
    a.heartbeat_at = m.now() - timedelta(minutes=5)
    db.commit()
    worker.recover_stale()
    db.expire_all()
    assert a.status == "failed" and "worker stopped" in a.error and {r.status for r in a.runs} == {"failed"}
