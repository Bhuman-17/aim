"""
0014_reminders.py — Reminder settings, quiet hours, the opt-in daily briefing, and reminder notifications.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0013

  preferences.reminders_on      "15 min before" and "deadline in N days" reminders (default on)
  preferences.reminder_minutes  how long before a session: 5 | 10 | 15 (default) | 30 | 60
  preferences.deadline_days     how many days before a goal's deadline: 1-14 (default 3)
  preferences.at_risk_alerts    "goal at risk" (skills/standing.py), at most once a week per goal
  preferences.quiet_start/end   no reminders or emails in this window (may cross midnight); both or neither
  preferences.briefing_email    opt-in daily briefing email (default off), at briefing_hour local time
  preferences.briefing_sent_on  the local date the last briefing went out (one a day)

  notifications.kind            + session_soon | deadline_soon | goal_at_risk
  notifications.dedupe_key      one notification per key per user (unique), so several app instances or
                                re-runs never repeat a reminder
  notifications.link            where the notification opens in the app (/calendar, /goals/{id})

  app_reminder_user_ids()       SECURITY DEFINER: the ids (and nothing else) of users who want reminders or
                                the briefing, so the reminder job can then work per user under RLS.

ADDITIVE: new columns have defaults; the old kinds stay valid; the previous app version keeps working.

Called by: models/preference.py, models/notification.py, repositories/reminder_repository.py
Tested in: tests/integration/test_reminders.py
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
ALTER TABLE preferences
    ADD COLUMN reminders_on boolean NOT NULL DEFAULT true,
    ADD COLUMN reminder_minutes smallint NOT NULL DEFAULT 15 CHECK (reminder_minutes IN (5, 10, 15, 30, 60)),
    ADD COLUMN deadline_days smallint NOT NULL DEFAULT 3 CHECK (deadline_days BETWEEN 1 AND 14),
    ADD COLUMN at_risk_alerts boolean NOT NULL DEFAULT true,
    ADD COLUMN quiet_start time,
    ADD COLUMN quiet_end time,
    ADD COLUMN briefing_email boolean NOT NULL DEFAULT false,
    ADD COLUMN briefing_hour smallint NOT NULL DEFAULT 7 CHECK (briefing_hour BETWEEN 0 AND 23),
    ADD COLUMN briefing_sent_on date,
    ADD CONSTRAINT preferences_quiet_pair CHECK ((quiet_start IS NULL) = (quiet_end IS NULL));

ALTER TABLE notifications DROP CONSTRAINT notifications_kind_check;
ALTER TABLE notifications ADD CONSTRAINT notifications_kind_check CHECK (kind IN (
    'autopilot_moved', 'plan_change', 'info', 'session_soon', 'deadline_soon', 'goal_at_risk'));
ALTER TABLE notifications
    ADD COLUMN dedupe_key varchar(120),
    ADD COLUMN link varchar(200);
CREATE UNIQUE INDEX ux_notifications_user_dedupe ON notifications (user_id, dedupe_key)
    WHERE dedupe_key IS NOT NULL;

CREATE FUNCTION app_reminder_user_ids() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT user_id FROM preferences WHERE reminders_on OR at_risk_alerts OR briefing_email
$$;
REVOKE ALL ON FUNCTION app_reminder_user_ids() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_reminder_user_ids() TO pilot_app;
"""

DOWNGRADE_SQL = """
DROP FUNCTION IF EXISTS app_reminder_user_ids();
DROP INDEX IF EXISTS ux_notifications_user_dedupe;
DELETE FROM notifications WHERE kind IN ('session_soon', 'deadline_soon', 'goal_at_risk');
ALTER TABLE notifications DROP COLUMN IF EXISTS link, DROP COLUMN IF EXISTS dedupe_key;
ALTER TABLE notifications DROP CONSTRAINT notifications_kind_check;
ALTER TABLE notifications ADD CONSTRAINT notifications_kind_check
    CHECK (kind IN ('autopilot_moved', 'plan_change', 'info'));
ALTER TABLE preferences
    DROP CONSTRAINT IF EXISTS preferences_quiet_pair,
    DROP COLUMN IF EXISTS briefing_sent_on, DROP COLUMN IF EXISTS briefing_hour,
    DROP COLUMN IF EXISTS briefing_email, DROP COLUMN IF EXISTS quiet_end, DROP COLUMN IF EXISTS quiet_start,
    DROP COLUMN IF EXISTS at_risk_alerts, DROP COLUMN IF EXISTS deadline_days,
    DROP COLUMN IF EXISTS reminder_minutes, DROP COLUMN IF EXISTS reminders_on;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
