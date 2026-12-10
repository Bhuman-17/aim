"""
0015_feedback_review.py — 👍/👎 feedback on plans and answers, and the reviewers' queue.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0014

  feedback       one 👍/👎 by a user on a plan or an answer. A 👎 may carry an excerpt (the plan, or
                 the user's message and AIm's reply) that the user chose to share with reviewers,
                 and an optional note. Deleted with the user (ON DELETE CASCADE).
  review_items   what reviewers look at: a 👎 (source feedback), a Safety Gate refusal (source
                 safety: the refusal category ONLY, never any text, and no link to the user or the
                 conversation), or an evaluation item that failed (source eval). Status
                 open -> escalated -> resolved, with a note and who handled it.

  app_is_reviewer() / app_is_admin()  read app.roles, which the API sets per transaction from the
                 verified sign-in token (db/session.py set_current_roles), exactly like app.user_id.
  app_queue_review(...)  SECURITY DEFINER: a signed-in user's 👎 (their own feedback row only) or a
                 refusal category goes into the queue, which the user can't read.

Row-level security: a user reads and writes only their own feedback; reviewers read all feedback and
the queue; only reviewers add eval items or change a status.

ADDITIVE: two new tables and functions; the previous app version keeps working.

Called by: models/feedback.py, repositories/review_repository.py
Tested in: tests/integration/test_review_queue.py
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE FUNCTION app_is_reviewer() RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT coalesce(current_setting('app.roles', true), '') ~ '(^|,)(reviewer|admin)(,|$)'
$$;
CREATE FUNCTION app_is_admin() RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT coalesce(current_setting('app.roles', true), '') ~ '(^|,)admin(,|$)'
$$;

CREATE TABLE feedback (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind        varchar(16) NOT NULL CHECK (kind IN ('plan', 'answer')),
    rating      varchar(4) NOT NULL CHECK (rating IN ('up', 'down')),
    excerpt     varchar(4000) NOT NULL DEFAULT '',
    note        varchar(1000) NOT NULL DEFAULT '',
    created_at  timestamptz NOT NULL DEFAULT now(),
    CHECK (rating = 'down' OR (excerpt = '' AND note = ''))
);
CREATE INDEX ix_feedback_created ON feedback (created_at DESC);

CREATE TABLE review_items (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source       varchar(16) NOT NULL CHECK (source IN ('feedback', 'safety', 'eval')),
    ref          varchar(160) NOT NULL UNIQUE,
    feedback_id  uuid REFERENCES feedback(id) ON DELETE CASCADE,
    category     varchar(60) NOT NULL DEFAULT '',
    summary      varchar(4000) NOT NULL DEFAULT '',
    status       varchar(12) NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'escalated', 'resolved')),
    note         varchar(1000) NOT NULL DEFAULT '',
    handled_by   uuid REFERENCES users(id) ON DELETE SET NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_review_items_status ON review_items (status, created_at DESC);

GRANT SELECT, INSERT ON feedback TO pilot_app;
GRANT SELECT, INSERT, UPDATE ON review_items TO pilot_app;
GRANT EXECUTE ON FUNCTION app_is_reviewer(), app_is_admin() TO pilot_app;

ALTER TABLE feedback ENABLE ROW LEVEL SECURITY;
CREATE POLICY feedback_add_own ON feedback FOR INSERT WITH CHECK (user_id = app_current_user_id());
CREATE POLICY feedback_read ON feedback FOR SELECT
    USING (user_id = app_current_user_id() OR app_is_reviewer());

ALTER TABLE review_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY review_items_read ON review_items FOR SELECT USING (app_is_reviewer());
CREATE POLICY review_items_add_eval ON review_items FOR INSERT
    WITH CHECK (app_is_reviewer() AND source = 'eval');
CREATE POLICY review_items_handle ON review_items FOR UPDATE
    USING (app_is_reviewer()) WITH CHECK (app_is_reviewer());

CREATE FUNCTION app_queue_review(p_source text, p_ref text, p_feedback uuid, p_category text, p_summary text)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    IF app_current_user_id() IS NULL THEN
        RAISE EXCEPTION 'not signed in' USING ERRCODE = '42501';
    END IF;
    IF p_source = 'feedback' THEN
        IF NOT EXISTS (SELECT 1 FROM feedback WHERE id = p_feedback AND user_id = app_current_user_id()
                       AND rating = 'down') THEN
            RAISE EXCEPTION 'not your feedback' USING ERRCODE = '42501';
        END IF;
    ELSIF p_source = 'safety' THEN
        IF p_feedback IS NOT NULL OR coalesce(p_summary, '') <> '' THEN
            RAISE EXCEPTION 'a refusal is queued by category only' USING ERRCODE = '22023';
        END IF;
    ELSE
        RAISE EXCEPTION 'unknown source' USING ERRCODE = '22023';
    END IF;
    INSERT INTO review_items (source, ref, feedback_id, category, summary)
    VALUES (p_source, left(p_ref, 160), p_feedback, left(coalesce(p_category, ''), 60), left(coalesce(p_summary, ''), 4000))
    ON CONFLICT (ref) DO NOTHING;
END;
$$;
REVOKE ALL ON FUNCTION app_queue_review(text, text, uuid, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_queue_review(text, text, uuid, text, text) TO pilot_app;
"""

DOWNGRADE_SQL = """
DROP FUNCTION IF EXISTS app_queue_review(text, text, uuid, text, text);
DROP TABLE IF EXISTS review_items;
DROP TABLE IF EXISTS feedback;
DROP FUNCTION IF EXISTS app_is_admin();
DROP FUNCTION IF EXISTS app_is_reviewer();
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
