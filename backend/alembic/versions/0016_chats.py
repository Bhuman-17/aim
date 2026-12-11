"""
0016_chats.py — Past chats on the server: a tidy title per conversation, and its transcript (messages,
question cards with the answers picked, the plan card, re-plan proposals) so a chat reopens exactly as
it was, on any device.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0015

  chats       one row per conversation (thread_id '<user_id>:<uuid>', as in the checkpoint tables).
              `title` is made by skills/chat_title.py from the first message, then from the plan
              ("Dubai family trip, 25–31 Dec"); `title_source` = 'user' once the user renames it, and
              then AIm never changes it again. `goal_id` is the goal booked from this chat (no foreign
              key: a goal may be deleted, the chat stays and just stops linking to it).
  chat_items  the transcript, in order: kind = user | assistant | questions | answers | plan |
              plan_change | picked_up | booked, payload = what the chat screen showed (jsonb).

Row-level security: a user sees and changes only their own chats and items. A thread id must start
with its owner's id, so a row can never point at someone else's conversation. Deleting the user
deletes both (ON DELETE CASCADE).

ADDITIVE: new tables only; the previous app version keeps working (it just doesn't write them).

Called by: repositories/chat_repository.py
Tested in: tests/integration/test_chats.py
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE chats (
    thread_id     text PRIMARY KEY,
    user_id       uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title         varchar(80) NOT NULL CHECK (length(btrim(title)) > 0),
    title_source  varchar(8) NOT NULL DEFAULT 'auto' CHECK (title_source IN ('auto', 'user')),
    goal_id       uuid,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (split_part(thread_id, ':', 1) = user_id::text AND length(split_part(thread_id, ':', 2)) > 0)
);
CREATE INDEX chats_user_recent_idx ON chats (user_id, updated_at DESC);

CREATE TABLE chat_items (
    id          bigserial PRIMARY KEY,
    thread_id   text NOT NULL REFERENCES chats(thread_id) ON DELETE CASCADE,
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind        varchar(12) NOT NULL
                CHECK (kind IN ('user', 'assistant', 'questions', 'answers', 'plan', 'plan_change',
                                'picked_up', 'booked')),
    payload     jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX chat_items_thread_idx ON chat_items (thread_id, id);

GRANT SELECT, INSERT, UPDATE, DELETE ON chats, chat_items TO pilot_app;
GRANT USAGE, SELECT ON SEQUENCE chat_items_id_seq TO pilot_app;

ALTER TABLE chats      ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_items ENABLE ROW LEVEL SECURITY;

CREATE POLICY chats_mine ON chats
    USING (user_id = app_current_user_id())
    WITH CHECK (user_id = app_current_user_id());
CREATE POLICY chat_items_mine ON chat_items
    USING (user_id = app_current_user_id())
    WITH CHECK (user_id = app_current_user_id());
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS chat_items;
DROP TABLE IF EXISTS chats;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
