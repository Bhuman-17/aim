"""
0011_user_facts.py — The Memory Keeper's table: short facts AIm remembers about a user.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0010

  user_facts  one fact per (user, key), e.g. home_city = "Pune", wake_time = "06:00".
              `category` groups them on the "You" page; `source` says whether AIm picked it up from
              a chat ('chat') or the user typed it ('user'). A new value for the same key replaces
              the old one (one value per key).

Health details are never stored unless the user explicitly asks (services/memory_service.py and
skills/memory_rules.py enforce this before any insert); the 'health' category exists only for
facts the user asked AIm to remember.

Row-level security: a user sees and changes only their own facts. Deleting the user deletes them
(ON DELETE CASCADE, so app_delete_my_account from 0008 needs no change).

ADDITIVE: a new table only; the previous app version keeps working.

Called by: repositories/fact_repository.py
Tested in: tests/integration/test_user_facts.py (runs only once the database is at 0011)
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE user_facts (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key         varchar(40) NOT NULL CHECK (key ~ '^[a-z][a-z0-9_]{0,39}$'),
    value       varchar(300) NOT NULL CHECK (length(btrim(value)) > 0),
    category    varchar(16) NOT NULL DEFAULT 'other'
                CHECK (category IN ('home', 'schedule', 'preference', 'people', 'work_study', 'health', 'other')),
    source      varchar(8) NOT NULL DEFAULT 'chat' CHECK (source IN ('chat', 'user')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, key)
);

GRANT SELECT, INSERT, UPDATE, DELETE ON user_facts TO pilot_app;

ALTER TABLE user_facts ENABLE ROW LEVEL SECURITY;

CREATE POLICY user_facts_mine ON user_facts
    USING (user_id = app_current_user_id())
    WITH CHECK (user_id = app_current_user_id());
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS user_facts;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
