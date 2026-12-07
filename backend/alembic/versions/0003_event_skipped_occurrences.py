"""
0003_event_skipped_occurrences.py — Lets one occurrence of a repeating event be moved or deleted.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0002

events.skipped_starts lists the start times of occurrences that no longer happen (like EXDATE in
RFC 5545). "Delete this one" adds the occurrence's start here; "Move this one" adds it here and
creates a one-off event at the new time. Row-level security on `events` is unchanged (same row).
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE events ADD COLUMN skipped_starts timestamptz[] NOT NULL DEFAULT '{}'")


def downgrade() -> None:
    op.execute("ALTER TABLE events DROP COLUMN skipped_starts")
