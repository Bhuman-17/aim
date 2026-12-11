"""
0018_photo_cache.py — Unsplash answers cached per search, shared by everyone, so a repeat plan for
"Dubai" costs no Unsplash request (the demo key allows 50 an hour).

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0017

  photo_cache  query_hash (sha256 of the normalised search words: the words themselves are NOT kept,
               so no user text is stored), photo (the public Unsplash photo: hotlink URL, alt text,
               photographer name and profile link) or NULL when Unsplash had no result, fetched_at.
               Rows older than 30 days are refreshed on the next use.

Row-level security is on, like every table: any signed-in request (app_current_user_id() set) may read
and add rows, because nothing in them belongs to a user.

ADDITIVE: a new table only; the previous app version keeps working.

Called by: repositories/photo_cache_repository.py
Tested in: tests/integration/test_photo_cache.py
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE photo_cache (
    query_hash  char(64) PRIMARY KEY,
    photo       jsonb,
    fetched_at  timestamptz NOT NULL DEFAULT now()
);

GRANT SELECT, INSERT, UPDATE ON photo_cache TO pilot_app;

ALTER TABLE photo_cache ENABLE ROW LEVEL SECURITY;

CREATE POLICY photo_cache_signed_in ON photo_cache
    USING (app_current_user_id() IS NOT NULL)
    WITH CHECK (app_current_user_id() IS NOT NULL);
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS photo_cache;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
