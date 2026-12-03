"""
0001_create_core_tables.py — Creates Pilot's Day 1 tables, the app role and row-level security.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade base

Written as plain SQL on purpose, so you can read exactly what the database will do.
Three parts:
  1. Tables (match app/models/*.py).
  2. Helper functions: who is the current user, which spaces can they see, first sign-in.
  3. Row-level security policies + grants for the runtime role `pilot_app`.
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES_SQL = """
CREATE TABLE users (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_sub      varchar(255) NOT NULL UNIQUE,
    email         varchar(320),
    display_name  varchar(200),
    timezone      varchar(64) NOT NULL DEFAULT 'Asia/Kolkata',
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE spaces (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind        varchar(16) NOT NULL CHECK (kind IN ('personal', 'team')),
    name        varchar(200) NOT NULL,
    owner_id    uuid NOT NULL REFERENCES users(id),
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE memberships (
    space_id    uuid NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role        varchar(16) NOT NULL CHECK (role IN ('owner', 'lead', 'member', 'viewer')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (space_id, user_id)
);
CREATE INDEX ix_memberships_user_id ON memberships(user_id);

CREATE TABLE preferences (
    user_id               uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    day_start             time NOT NULL DEFAULT '06:30',
    day_end               time NOT NULL DEFAULT '23:00',
    work_weekdays         smallint[] NOT NULL DEFAULT '{0,1,2,3,4,5,6}',
    focus_level           varchar(16) NOT NULL DEFAULT 'medium' CHECK (focus_level IN ('low', 'medium', 'high')),
    max_sessions_per_day  integer NOT NULL DEFAULT 2 CHECK (max_sessions_per_day BETWEEN 1 AND 8),
    approval_mode         varchar(16) NOT NULL DEFAULT 'ask' CHECK (approval_mode IN ('ask', 'auto')),
    updated_at            timestamptz NOT NULL DEFAULT now(),
    CHECK (day_end > day_start)
);

CREATE TABLE goals (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id        uuid NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
    created_by      uuid NOT NULL REFERENCES users(id),
    goal_type       varchar(16) NOT NULL CHECK (goal_type IN ('study', 'project', 'work', 'trip', 'personal')),
    title           varchar(300) NOT NULL,
    deadline        timestamptz NOT NULL,
    priority        varchar(16) NOT NULL DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high')),
    importance      varchar(16) NOT NULL DEFAULT 'normal' CHECK (importance IN ('flexible', 'normal', 'critical')),
    priority_score  integer CHECK (priority_score BETWEEN 0 AND 100),
    status          varchar(16) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'planned', 'done', 'archived')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_goals_space_id ON goals(space_id);

CREATE TABLE goal_answers (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    goal_id     uuid NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    question    text NOT NULL,
    answer      text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE steps (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    goal_id          uuid NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    position         integer NOT NULL,
    title            varchar(300) NOT NULL,
    description      text,
    size             varchar(16) NOT NULL CHECK (size IN ('small', 'medium', 'large')),
    est_minutes      integer NOT NULL CHECK (est_minutes > 0),
    prereq_step_ids  uuid[] NOT NULL DEFAULT '{}',
    source_ref       jsonb,
    assignee_id      uuid REFERENCES users(id),
    status           varchar(16) NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'in_progress', 'done')),
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (goal_id, position)
);

CREATE TABLE events (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id    uuid NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
    owner_id    uuid NOT NULL REFERENCES users(id),
    title       varchar(300) NOT NULL,
    starts_at   timestamptz NOT NULL,
    ends_at     timestamptz NOT NULL,
    kind        varchar(16) NOT NULL DEFAULT 'fixed' CHECK (kind IN ('fixed', 'flexible')),
    recurrence  varchar(300),
    source      varchar(16) NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'chat', 'google')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_events_end_after_start CHECK (ends_at > starts_at)
);
CREATE INDEX ix_events_space_time ON events(space_id, starts_at);

CREATE TABLE work_sessions (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    step_id         uuid NOT NULL REFERENCES steps(id) ON DELETE CASCADE,
    user_id         uuid NOT NULL REFERENCES users(id),
    starts_at       timestamptz NOT NULL,
    ends_at         timestamptz NOT NULL,
    status          varchar(16) NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'done', 'partial', 'missed')),
    actual_minutes  integer CHECK (actual_minutes >= 0),
    is_pinned       boolean NOT NULL DEFAULT false,
    created_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_work_sessions_end_after_start CHECK (ends_at > starts_at)
);
CREATE INDEX ix_work_sessions_user_time ON work_sessions(user_id, starts_at);

CREATE TABLE plan_changes (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    goal_id       uuid REFERENCES goals(id) ON DELETE CASCADE,
    requested_by  uuid NOT NULL REFERENCES users(id),
    reason        text NOT NULL,
    before        jsonb NOT NULL DEFAULT '[]',
    after         jsonb NOT NULL DEFAULT '[]',
    status        varchar(16) NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'applied', 'rejected', 'undone')),
    created_at    timestamptz NOT NULL DEFAULT now(),
    applied_at    timestamptz
);
"""

FUNCTIONS_SQL = """
-- Who is asking? Set per transaction by app/db/session.py. NULL when not set (sees nothing).
CREATE FUNCTION app_current_user_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
    SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
$$;

-- Which spaces may the current user see? SECURITY DEFINER runs as the table owner, which
-- avoids a policy on `memberships` having to read `memberships` (infinite recursion).
CREATE FUNCTION app_user_space_ids() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT space_id FROM memberships WHERE user_id = app_current_user_id()
$$;

-- First sign-in: find or create the user, their personal space and default preferences.
-- The only way to touch `users` before we know who the caller is.
CREATE FUNCTION app_get_or_create_user(p_sub text, p_email text, p_name text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_user_id  uuid;
    v_space_id uuid;
BEGIN
    SELECT id INTO v_user_id FROM users WHERE auth_sub = p_sub;
    IF v_user_id IS NOT NULL THEN
        RETURN v_user_id;
    END IF;

    INSERT INTO users (auth_sub, email, display_name) VALUES (p_sub, p_email, p_name)
    ON CONFLICT (auth_sub) DO UPDATE SET email = EXCLUDED.email
    RETURNING id INTO v_user_id;

    INSERT INTO spaces (kind, name, owner_id) VALUES ('personal', 'Personal', v_user_id)
    RETURNING id INTO v_space_id;
    INSERT INTO memberships (space_id, user_id, role) VALUES (v_space_id, v_user_id, 'owner');
    INSERT INTO preferences (user_id) VALUES (v_user_id);
    RETURN v_user_id;
END;
$$;
"""

RLS_SQL = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pilot_app') THEN
        CREATE ROLE pilot_app LOGIN;  -- set its password yourself: ALTER ROLE pilot_app PASSWORD '...';
    END IF;
END $$;

GRANT USAGE ON SCHEMA public TO pilot_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON
    users, spaces, memberships, preferences, goals, goal_answers, steps, events, work_sessions, plan_changes
    TO pilot_app;
GRANT EXECUTE ON FUNCTION app_current_user_id(), app_user_space_ids(), app_get_or_create_user(text, text, text)
    TO pilot_app;

ALTER TABLE users          ENABLE ROW LEVEL SECURITY;
ALTER TABLE spaces         ENABLE ROW LEVEL SECURITY;
ALTER TABLE memberships    ENABLE ROW LEVEL SECURITY;
ALTER TABLE preferences    ENABLE ROW LEVEL SECURITY;
ALTER TABLE goals          ENABLE ROW LEVEL SECURITY;
ALTER TABLE goal_answers   ENABLE ROW LEVEL SECURITY;
ALTER TABLE steps          ENABLE ROW LEVEL SECURITY;
ALTER TABLE events         ENABLE ROW LEVEL SECURITY;
ALTER TABLE work_sessions  ENABLE ROW LEVEL SECURITY;
ALTER TABLE plan_changes   ENABLE ROW LEVEL SECURITY;

-- Each policy: USING = which rows you can see/change; WITH CHECK = which rows you may write.
CREATE POLICY users_self ON users
    USING (id = app_current_user_id()) WITH CHECK (id = app_current_user_id());

CREATE POLICY spaces_member ON spaces
    USING (id IN (SELECT app_user_space_ids()))
    WITH CHECK (owner_id = app_current_user_id());

CREATE POLICY memberships_member ON memberships
    USING (space_id IN (SELECT app_user_space_ids()))
    WITH CHECK (space_id IN (SELECT app_user_space_ids()));

CREATE POLICY preferences_self ON preferences
    USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());

CREATE POLICY goals_in_my_spaces ON goals
    USING (space_id IN (SELECT app_user_space_ids()))
    WITH CHECK (space_id IN (SELECT app_user_space_ids()));

-- Child tables inherit visibility from their goal (the subquery is itself filtered by goals' policy).
CREATE POLICY goal_answers_via_goal ON goal_answers
    USING (goal_id IN (SELECT id FROM goals)) WITH CHECK (goal_id IN (SELECT id FROM goals));

CREATE POLICY steps_via_goal ON steps
    USING (goal_id IN (SELECT id FROM goals)) WITH CHECK (goal_id IN (SELECT id FROM goals));

CREATE POLICY plan_changes_via_goal ON plan_changes
    USING (goal_id IS NULL AND requested_by = app_current_user_id() OR goal_id IN (SELECT id FROM goals))
    WITH CHECK (requested_by = app_current_user_id());

CREATE POLICY events_in_my_spaces ON events
    USING (space_id IN (SELECT app_user_space_ids()))
    WITH CHECK (space_id IN (SELECT app_user_space_ids()) AND owner_id = app_current_user_id());

CREATE POLICY work_sessions_via_step ON work_sessions
    USING (step_id IN (SELECT id FROM steps))
    WITH CHECK (step_id IN (SELECT id FROM steps));
"""

DROP_SQL = """
DROP TABLE IF EXISTS plan_changes, work_sessions, events, steps, goal_answers, goals,
    preferences, memberships, spaces, users CASCADE;
DROP FUNCTION IF EXISTS app_get_or_create_user(text, text, text);
DROP FUNCTION IF EXISTS app_user_space_ids();
DROP FUNCTION IF EXISTS app_current_user_id();
"""


def upgrade() -> None:
    op.execute(TABLES_SQL)
    op.execute(FUNCTIONS_SQL)
    op.execute(RLS_SQL)


def downgrade() -> None:
    op.execute(DROP_SQL)
