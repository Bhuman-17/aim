"""
0012_autonomy_notifications.py — How much AIm may do on its own, and the notifications it sends.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0011

  preferences.autonomy  'assistant' | 'copilot' (default) | 'autopilot'
      assistant  AIm suggests; nothing in the calendar changes without the user's tap.
      copilot    AIm prepares each change; one tap to approve (the old approval_mode 'ask').
      autopilot  AIm moves small sessions (30 min or less) itself, always with Undo and a
                 notification; bigger moves still wait for the user (skills/autonomy.py).
      Users who had approval_mode 'auto' start on autopilot. approval_mode stays (the previous
      app version reads it); the app keeps it in step (autopilot -> 'auto', else 'ask').

  notifications  what AIm tells the user it did (e.g. "Moved Couch-to-5K run to 07:00"), with the
                 plan change it can undo. read_at is set when the user has seen it.

Row-level security: a user sees and changes only their own notifications. Deleting the user deletes
them (ON DELETE CASCADE); deleting a plan change keeps the notification without its link.

ADDITIVE: one column with a default and one new table; the previous app version keeps working.

Called by: models/preference.py, models/notification.py, repositories/notification_repository.py
Tested in: tests/integration/test_autonomy.py (runs only once the database is at 0012)
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
ALTER TABLE preferences
    ADD COLUMN autonomy varchar(16) NOT NULL DEFAULT 'copilot'
    CHECK (autonomy IN ('assistant', 'copilot', 'autopilot'));
UPDATE preferences SET autonomy = 'autopilot' WHERE approval_mode = 'auto';

CREATE TABLE notifications (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind            varchar(24) NOT NULL CHECK (kind IN ('autopilot_moved', 'plan_change', 'info')),
    title           varchar(200) NOT NULL,
    body            varchar(1000) NOT NULL DEFAULT '',
    plan_change_id  uuid REFERENCES plan_changes(id) ON DELETE SET NULL,
    read_at         timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_notifications_user_created ON notifications (user_id, created_at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON notifications TO pilot_app;

ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;

CREATE POLICY notifications_mine ON notifications
    USING (user_id = app_current_user_id())
    WITH CHECK (user_id = app_current_user_id());
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS notifications;
ALTER TABLE preferences DROP COLUMN IF EXISTS autonomy;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
