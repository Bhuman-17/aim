"""
db_target.py — Which database the integration tests use, decided in ONE place.

Called by: every tests/integration/test_*.py (OWNER_URL, SKIP_REASON) and tests/integration/conftest.py
Calls:     app.core.config.get_settings (reads the project-root .env)
Tested in: scripts/qa.sh (the "database tests" line shows whether they ran or were skipped)

Order:
  1. AIM_SKIP_DB_TESTS=1            -> skip (explicit opt-out)
  2. TEST_DB_OWNER_URL              -> that database (e.g. a throwaway Postgres)
  3. DB_URL set in .env/environment -> DB_MIGRATION_URL (the owner role; tests switch to pilot_app
                                       inside each transaction, exactly like the app)
  4. otherwise                      -> skip, with a reason scripts/qa.sh prints loudly
Then: if the database is not at this code's newest migration, every test skips with
MIGRATION_PENDING (the tests would test code the database can't run yet). Tests never migrate.
Every test runs inside a transaction that is rolled back; conftest.py fails the run if any test
user ("test|..." auth_sub) is left behind. The URL is never printed.
"""

from __future__ import annotations

import os

SKIP_REASON = "DB_TESTS_SKIPPED: no database configured (set DB_URL in .env or TEST_DB_OWNER_URL)"


def _owner_url() -> str | None:
    if os.environ.get("AIM_SKIP_DB_TESTS") == "1":
        return None
    explicit = os.environ.get("TEST_DB_OWNER_URL")
    if explicit:
        return explicit
    try:
        from app.core.config import get_settings

        settings = get_settings()
    except Exception:  # no usable settings: behave like "no database"
        return None
    if not settings.db_url or not settings.db_migration_url:
        return None
    return settings.db_migration_url.replace("postgresql+psycopg://", "postgresql://", 1)


def _code_head() -> str:
    from pathlib import Path

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[2]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    return str(head)


def _database_revision(url: str) -> str | None:
    import psycopg

    from app.db.connect_retry import connect_with_retry

    with connect_with_retry(lambda: psycopg.connect(url), retry_on=(psycopg.OperationalError,)) as conn:
        row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
        conn.rollback()
    return str(row[0]) if row else None


OWNER_URL = _owner_url()
if OWNER_URL:
    _head, _db = _code_head(), _database_revision(OWNER_URL)
    if _db != _head:
        SKIP_REASON = (
            f"MIGRATION_PENDING: the database is at {_db}, this code needs {_head}. "
            "Run: cd backend && uv run alembic upgrade head"
        )
        OWNER_URL = None
