"""Real scanner runs through the worker. Skipped, and reported as skipped, where a scanner is not installed."""
import shutil

import pytest
from conftest import SAMPLES, zip_dir
from test_api import new_app, put_file

from tutusec import models as m
from tutusec import worker
from tutusec.config import get_settings


def need(binary):
    return pytest.mark.skipif(not shutil.which(binary), reason=f"{binary} is not installed")


def assess(api, app_id, sample, categories):
    art = put_file(api, app_id, zip_dir(SAMPLES / sample), "shop.zip").json()["id"]
    rid = api.post("/api/assessments", json={"application_id": app_id, "artifact_id": art, "categories": categories}).json()["id"]
    assert worker.claim() == rid
    worker.process(rid)
    return api.get(f"/api/assessments/{rid}").json()


@need(get_settings().semgrep_bin)
def test_semgrep_finds_and_verifies_the_sql_injection(api, db):
    app_id = new_app(api)
    a = assess(api, app_id, "demo-shop", ["source"])
    assert a["status"] == "completed", a["runs"]
    sqli = next(f for f in api.get("/api/findings").json()["items"] if f["rule_id"] == "tutusec-js-sql-injection")
    assert (sqli["location"], sqli["severity"], sqli["status"]) == ("src/server.js", "critical", "open")
    lines = (SAMPLES / "demo-shop/src/server.js").read_text().splitlines()
    assert "db.query" in lines[sqli["line"] - 1], "the reported line must be the vulnerable line"
    assess(api, app_id, "demo-shop-fixed", ["source"])
    after = api.get(f"/api/findings/{sqli['id']}").json()
    assert after["status"] == "fixed" and after["events"][0]["kind"] == "verified_fixed"


@need(get_settings().osv_bin)
def test_osv_reports_the_vulnerable_lodash(api):
    a = assess(api, new_app(api), "demo-shop", ["dependencies"])
    run = a["runs"][0]
    if run["status"] == "failed":
        pytest.skip(f"OSV-Scanner could not reach its database: {run['reason']}")
    assert any(f["component"].startswith("lodash 4.17.15") for f in api.get("/api/findings").json()["items"])


def test_built_in_engines_run_everywhere(api, db):
    a = assess(api, new_app(api), "demo-shop", ["configuration"])
    assert a["status"] == "completed" and sum(a["counts"].values()) > 0
    assert db.query(m.Finding).filter(m.Finding.evidence.contains("sk_live_")).count() == 0
