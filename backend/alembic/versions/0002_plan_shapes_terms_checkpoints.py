"""
0002_plan_shapes_terms_checkpoints.py — Plan shapes, the consent timestamp and private chat memory.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0001

Four parts:
  1. goals.domain (free text) and goals.plan_shape (effort | countdown | routine | itinerary);
     goal_type becomes an optional broad tag.
  2. users.terms_accepted_at: the app is blocked until the consent screen is accepted.
  3. The LangGraph checkpoint tables (conversation memory), created here instead of by
     PostgresSaver.setup() so they get row-level security like every other table.
     A thread id always starts with the user's id ("<user_id>:<uuid>"), and the policy only shows
     a user their own threads. The SQL mirrors langgraph-checkpoint-postgres MIGRATIONS 0-9
     (tests/unit/agents/test_checkpoint_migrations.py fails if the library adds a new one).
  4. Lets the migration (owner) role switch to pilot_app, so the RLS tests can act as the app.
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

GOALS_USERS_SQL = """
ALTER TABLE goals ADD COLUMN domain varchar(80);
ALTER TABLE goals ADD COLUMN plan_shape varchar(16) NOT NULL DEFAULT 'effort'
    CHECK (plan_shape IN ('effort', 'countdown', 'routine', 'itinerary'));
ALTER TABLE goals ALTER COLUMN goal_type DROP NOT NULL;

ALTER TABLE users ADD COLUMN terms_accepted_at timestamptz;
"""

CHECKPOINT_SQL = """
CREATE TABLE checkpoint_migrations (v integer PRIMARY KEY);
CREATE TABLE checkpoints (
    thread_id             text NOT NULL,
    checkpoint_ns         text NOT NULL DEFAULT '',
    checkpoint_id         text NOT NULL,
    parent_checkpoint_id  text,
    type                  text,
    checkpoint            jsonb NOT NULL,
    metadata              jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);
CREATE TABLE checkpoint_blobs (
    thread_id      text NOT NULL,
    checkpoint_ns  text NOT NULL DEFAULT '',
    channel        text NOT NULL,
    version        text NOT NULL,
    type           text NOT NULL,
    blob           bytea,
    PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
);
CREATE TABLE checkpoint_writes (
    thread_id      text NOT NULL,
    checkpoint_ns  text NOT NULL DEFAULT '',
    checkpoint_id  text NOT NULL,
    task_id        text NOT NULL,
    idx            integer NOT NULL,
    channel        text NOT NULL,
    type           text,
    blob           bytea NOT NULL,
    task_path      text NOT NULL DEFAULT '',
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);
CREATE INDEX checkpoints_thread_id_idx ON checkpoints(thread_id);
CREATE INDEX checkpoint_blobs_thread_id_idx ON checkpoint_blobs(thread_id);
CREATE INDEX checkpoint_writes_thread_id_idx ON checkpoint_writes(thread_id);
INSERT INTO checkpoint_migrations (v) SELECT generate_series(0, 9);

-- The thread belongs to the user whose id comes before the first ':'.
CREATE FUNCTION app_owns_thread(p_thread_id text) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT split_part(p_thread_id, ':', 1) = app_current_user_id()::text
$$;

GRANT SELECT ON checkpoint_migrations TO pilot_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON checkpoints, checkpoint_blobs, checkpoint_writes TO pilot_app;
GRANT EXECUTE ON FUNCTION app_owns_thread(text) TO pilot_app;

ALTER TABLE checkpoints        ENABLE ROW LEVEL SECURITY;
ALTER TABLE checkpoint_blobs   ENABLE ROW LEVEL SECURITY;
ALTER TABLE checkpoint_writes  ENABLE ROW LEVEL SECURITY;

CREATE POLICY checkpoints_own_threads ON checkpoints
    USING (app_owns_thread(thread_id)) WITH CHECK (app_owns_thread(thread_id));
CREATE POLICY checkpoint_blobs_own_threads ON checkpoint_blobs
    USING (app_owns_thread(thread_id)) WITH CHECK (app_owns_thread(thread_id));
CREATE POLICY checkpoint_writes_own_threads ON checkpoint_writes
    USING (app_owns_thread(thread_id)) WITH CHECK (app_owns_thread(thread_id));
"""

# PostgreSQL 16+ needs "WITH SET TRUE" for SET ROLE; older versions grant it with plain membership.
SET_ROLE_SQL = """
DO $$
BEGIN
    IF NOT pg_has_role(current_user, 'pilot_app', 'SET') THEN
        IF current_setting('server_version_num')::int >= 160000 THEN
            EXECUTE format('GRANT pilot_app TO %I WITH SET TRUE, INHERIT FALSE', current_user);
        ELSE
            EXECUTE format('GRANT pilot_app TO %I', current_user);
        END IF;
    END IF;
END $$;
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS checkpoint_writes, checkpoint_blobs, checkpoints, checkpoint_migrations;
DROP FUNCTION IF EXISTS app_owns_thread(text);
ALTER TABLE users DROP COLUMN IF EXISTS terms_accepted_at;
UPDATE goals SET goal_type = 'personal' WHERE goal_type IS NULL;
ALTER TABLE goals ALTER COLUMN goal_type SET NOT NULL;
ALTER TABLE goals DROP COLUMN IF EXISTS plan_shape;
ALTER TABLE goals DROP COLUMN IF EXISTS domain;
"""


def upgrade() -> None:
    op.execute(GOALS_USERS_SQL)
    op.execute(CHECKPOINT_SQL)
    op.execute(SET_ROLE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
