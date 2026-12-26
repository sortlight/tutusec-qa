"""Tests run on SQLite with throwaway storage. No network, Docker or API key is needed."""
import io
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="tutusec-tests-"))
os.environ.update({
    "TUTUSEC_DATABASE_URL": f"sqlite:///{TMP}/test.db", "TUTUSEC_DATA_DIR": str(TMP / "data"), "TUTUSEC_WORK_DIR": str(TMP / "work"),
    "TUTUSEC_ACCESS_TOKEN": "test-access-token-0123456789", "TUTUSEC_SIGNING_KEY": "test-signing-key-0123456789abcdef",  # gitleaks:allow, made up for tests
    "TUTUSEC_CORS_ORIGINS": "https://qa.example.com", "TUTUSEC_MAX_UPLOAD_MB": "20", "TUTUSEC_MAX_EXTRACTED_MB": "30", "TUTUSEC_MAX_FILE_MB": "15", "TUTUSEC_MAX_ENTRIES": "200",
    "TUTUSEC_ALLOWED_PRIVATE_TARGETS": "localhost:9911", "TUTUSEC_AI_PROVIDER": "none",
    "TUTUSEC_RUNNER_URL": "", "TUTUSEC_ZAP_URL": "", "TUTUSEC_MOBSF_URL": "",
})
for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
    os.environ.pop(key, None)

from fastapi.testclient import TestClient  # noqa: E402

from tutusec import models as m  # noqa: E402
from tutusec.config import get_settings  # noqa: E402
from tutusec.db import Base, get_engine, new_session  # noqa: E402
from tutusec.main import app  # noqa: E402
from tutusec.security import throttle  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(autouse=True)
def fresh():
    for d in (get_settings().data_dir, get_settings().work_dir):
        shutil.rmtree(d, ignore_errors=True)
    get_settings().ensure_dirs()
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    throttle.fails.clear()


@pytest.fixture
def db():
    with new_session() as s:
        yield s


@pytest.fixture
def anon():
    return TestClient(app)


@pytest.fixture
def api(anon):
    r = anon.post("/api/session", json={"access_token": "test-access-token-0123456789"})
    anon.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return anon


def make_zip(files: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buf.getvalue()


def zip_dir(path: Path) -> bytes:
    return make_zip({str(p.relative_to(path.parent)): p.read_bytes() for p in sorted(path.rglob("*")) if p.is_file()})


@pytest.fixture
def archive(tmp_path):
    def build(files, name="a.zip"):
        p = tmp_path / name
        p.write_bytes(files if isinstance(files, bytes) else make_zip(files))
        return p
    return build


@pytest.fixture
def seeded(db):
    """An application with one finished-looking assessment, for tests of the storage rules."""
    application = m.Application(name="Shop")
    db.add(application)
    db.flush()

    def assessment(engine="semgrep", **kw):
        a = m.Assessment(application_id=application.id, categories=["source"], config={}, runs=[m.EngineRun(engine=engine, categories=["source"], position=0)], **kw)
        db.add(a)
        db.flush()
        return a, a.runs[0]
    return db, application, assessment
