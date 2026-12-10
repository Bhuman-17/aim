"""
0013_goal_links_budget.py — Keep a plan's "Book and do" links and budget split with its goal.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0012

  goals.links   jsonb list of {kind, label, url, source}, the links shown on the plan preview
                (skills/link_builder.py + checked search results). '[]' for older goals.
  goals.budget  jsonb {total_inr, per_person, lines: [{label, percent, amount_inr}]} or NULL:
                the user's own total split by the playbook's fixed table (skills/budget.py).

Both are copied from the approved preview, so the Goal page shows exactly what the user approved.
Row-level security: goals already has its policies; new columns follow them.

ADDITIVE: two nullable/defaulted columns; the previous app version keeps working.

Called by: models/goal.py, services/plan_service.py (approve_plan)
Tested in: tests/integration/test_plan_flow.py (links and budget saved on approve)
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
ALTER TABLE goals
    ADD COLUMN links jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(links) = 'array'),
    ADD COLUMN budget jsonb CHECK (budget IS NULL OR jsonb_typeof(budget) = 'object');
"""

DOWNGRADE_SQL = """
ALTER TABLE goals DROP COLUMN IF EXISTS budget, DROP COLUMN IF EXISTS links;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
