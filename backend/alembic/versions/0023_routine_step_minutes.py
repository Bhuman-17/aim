"""
0023_routine_step_minutes.py — Existing routine plans: a step's minutes become the total of its booked
sessions, so the plan page shows the hours that are really in the calendar (found on production,
12 Dec 2026: "12 h" on the page, 5 h 45 min booked).

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0022   (keeps the corrected minutes: the old estimates were wrong)

New plans are saved this way by services/plan_service.step_minutes. Only steps of `routine` plans that
have sessions change; missed sessions are left out, because their work is booked again later.

DATA ONLY: no table or column changes; the previous app version keeps working.

Called by: alembic (deploy)
Tested in: tests/integration/test_plan_approve.py (new plans); run on the development database first
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
UPDATE steps st
SET est_minutes = booked.minutes
FROM (
    SELECT ws.step_id, (sum(extract(epoch FROM ws.ends_at - ws.starts_at)) / 60)::int AS minutes
    FROM work_sessions ws
    WHERE ws.status <> 'missed'
    GROUP BY ws.step_id
) booked, goals g
WHERE booked.step_id = st.id AND g.id = st.goal_id AND g.plan_shape = 'routine'
  AND booked.minutes > 0 AND st.est_minutes <> booked.minutes;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    pass
