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


OWNER_URL = _owner_url()
