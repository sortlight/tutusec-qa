from alembic import context

from tutusec import models  # noqa: F401 - registers the tables
from tutusec.config import get_settings
from tutusec.db import Base, get_engine

if get_settings().database_url.startswith("sqlite:///"):
    get_settings().ensure_dirs()

with get_engine().connect() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata, render_as_batch=conn.dialect.name == "sqlite", compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
