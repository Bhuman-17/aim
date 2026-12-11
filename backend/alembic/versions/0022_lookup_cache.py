"""
0022_lookup_cache.py — A shared cache for the trip extras (AIm v2): OpenStreetMap places, Open-Meteo
forecasts and Frankfurter exchange rates, so a repeat trip to "Dubai" costs no outside request
(Nominatim allows one request a second and asks apps to cache).

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0021

  lookup_cache  key_hash (sha256 of the kind and normalised inputs: place names are NOT kept),
                kind (place | weather | rate), value (the public answer, or NULL for "not found"),
                fetched_at. Readers ignore rows older than the kind's lifetime (90 days / 3 h / 12 h).

Row-level security is on, like every table: any signed-in request may read and add rows, because
nothing in them belongs to a user (same rule as photo_cache, migration 0018).

ADDITIVE: a new table only; the previous app version keeps working.

Called by: repositories/lookup_cache_repository.py
Tested in: tests/integration/test_trip_cache.py
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE lookup_cache (
    key_hash    char(64) PRIMARY KEY,
    kind        varchar(16) NOT NULL CHECK (kind IN ('place', 'weather', 'rate')),
    value       jsonb,
    fetched_at  timestamptz NOT NULL DEFAULT now()
);

GRANT SELECT, INSERT, UPDATE ON lookup_cache TO pilot_app;

ALTER TABLE lookup_cache ENABLE ROW LEVEL SECURITY;

CREATE POLICY lookup_cache_signed_in ON lookup_cache
    USING (app_current_user_id() IS NOT NULL)
    WITH CHECK (app_current_user_id() IS NOT NULL);
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS lookup_cache;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
