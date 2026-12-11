"""
0017_goal_revisions.py — Changing a booked plan later, with preview → approve → undo.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0016

  goal_revisions  one proposed or applied change to a goal: from the Goal page (rename / move / delete
                  / add steps, deadline, hours per day, budget) or from the chat ("make it cheaper",
                  "move it to January", "Change my answers" after booking).
                  `before` and `after` are snapshots (goal fields, steps, future planned sessions) so
                  Approve applies `after` and Undo puts `before` back. Done work is never in either:
                  done / partial / missed sessions are not touched, and a step with done work can't be
                  removed (skills/goal_edit.py).
                  status: proposed -> applied -> undone, or proposed -> rejected.

Row-level security: a user sees and changes only their own revisions (user_id = the current user).
Deleting the goal or the user deletes them (ON DELETE CASCADE).

ADDITIVE: a new table only; the previous app version keeps working.

Called by: repositories/goal_revision_repository.py
Tested in: tests/integration/test_goal_edits.py
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE goal_revisions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    goal_id     uuid NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source      varchar(8) NOT NULL CHECK (source IN ('page', 'chat')),
    status      varchar(10) NOT NULL DEFAULT 'proposed'
                CHECK (status IN ('proposed', 'applied', 'rejected', 'undone')),
    summary     jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(summary) = 'array'),
    before      jsonb NOT NULL,
    after       jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    decided_at  timestamptz
);
CREATE INDEX goal_revisions_goal_idx ON goal_revisions (goal_id, created_at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON goal_revisions TO pilot_app;

ALTER TABLE goal_revisions ENABLE ROW LEVEL SECURITY;

CREATE POLICY goal_revisions_mine ON goal_revisions
    USING (user_id = app_current_user_id())
    WITH CHECK (user_id = app_current_user_id());
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS goal_revisions;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
