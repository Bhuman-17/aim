"""
0021_weekly_checkin.py — The opt-in weekly check-in email (AIm v2): off by default, sent on Sunday
evening, once a week (skills/weekly_checkin.py).

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0020

  preferences.weekly_email    false by default; the user turns it on under You -> Reminders.
  preferences.weekly_sent_on  the Sunday it was last sent (so it goes once a week).

Row-level security: unchanged; the existing policy on preferences covers the new columns.
ADDITIVE: new defaulted / nullable columns; the previous app version keeps working.

Called by: models/preference.py, services/reminder_service.py, services/me_service.py
Tested in: tests/unit/skills/test_weekly_checkin.py, tests/unit/services/test_reminder_service.py
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
ALTER TABLE preferences ADD COLUMN weekly_email boolean NOT NULL DEFAULT false;
ALTER TABLE preferences ADD COLUMN weekly_sent_on date;
"""

DOWNGRADE_SQL = """
ALTER TABLE preferences DROP COLUMN IF EXISTS weekly_sent_on;
ALTER TABLE preferences DROP COLUMN IF EXISTS weekly_email;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
