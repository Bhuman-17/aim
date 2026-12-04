"""
Row-level security tests: one user must never see or change another user's data.

Needs a real Postgres with migration 0001 applied. Set TEST_DB_OWNER_URL, e.g.
    TEST_DB_OWNER_URL=postgresql://pilot_owner@localhost:5432/pilot_test
The test switches to the `pilot_app` role inside each transaction, exactly like the app.
Skipped automatically when TEST_DB_OWNER_URL is not set (so the default test run needs no database).
"""

import os
import uuid

import pytest

from app.db.connect_retry import connect_with_retry

psycopg = pytest.importorskip("psycopg")
DB_URL = os.environ.get("TEST_DB_OWNER_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="TEST_DB_OWNER_URL not set")


def connect(**kwargs):
    """psycopg.connect, retried on a Neon wake-up / DNS hiccup (like the app's own connections)."""
    return connect_with_retry(lambda: psycopg.connect(DB_URL, **kwargs), retry_on=(psycopg.OperationalError,))


def as_user(cur, user_id):
    cur.execute("SET LOCAL ROLE pilot_app")
    if user_id is not None:
        cur.execute("SELECT set_config('app.user_id', %s, true)", (str(user_id),))


@pytest.fixture()
def two_users():
    suffix = uuid.uuid4().hex[:8]
    with connect(autocommit=False) as conn, conn.cursor() as cur:
        as_user(cur, None)
        cur.execute("SELECT app_get_or_create_user(%s, NULL, 'Alice')", (f"test|alice-{suffix}",))
        alice = cur.fetchone()[0]
        cur.execute("SELECT app_get_or_create_user(%s, NULL, 'Bob')", (f"test|bob-{suffix}",))
        bob = cur.fetchone()[0]
        conn.commit()
    return alice, bob


def test_no_user_set_sees_nothing(two_users):
    with connect() as conn, conn.cursor() as cur:
        as_user(cur, None)
        cur.execute("SELECT count(*) FROM users")
        assert cur.fetchone()[0] == 0


def test_users_cannot_see_or_change_each_others_goals(two_users):
    alice, bob = two_users
    with connect() as conn:
        with conn.cursor() as cur:
            as_user(cur, alice)
            cur.execute("SELECT id FROM spaces WHERE kind = 'personal'")
            alice_space = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO goals (space_id, created_by, goal_type, title, deadline) "
                "VALUES (%s, %s, 'project', 'Agentic RAG', now() + interval '30 days')",
                (alice_space, alice),
            )
        conn.commit()

        with conn.cursor() as cur:
            as_user(cur, bob)
            cur.execute("SELECT count(*) FROM goals WHERE space_id = %s", (alice_space,))
            assert cur.fetchone()[0] == 0
            cur.execute("UPDATE goals SET title = 'changed by bob' WHERE space_id = %s", (alice_space,))
            assert cur.rowcount == 0
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute(
                    "INSERT INTO goals (space_id, created_by, goal_type, title, deadline) "
                    "VALUES (%s, %s, 'project', 'Hijack', now())",
                    (alice_space, bob),
                )
        conn.rollback()


def test_chat_threads_are_private(two_users):
    """Conversation memory (LangGraph checkpoints) follows the same rule: own threads only."""
    alice, bob = two_users
    thread = f"{alice}:{uuid.uuid4()}"
    with connect() as conn:
        with conn.cursor() as cur:
            as_user(cur, alice)
            cur.execute(
                "INSERT INTO checkpoints (thread_id, checkpoint_id, checkpoint) VALUES (%s, 'c1', '{}')",
                (thread,),
            )
        conn.commit()

        with conn.cursor() as cur:
            as_user(cur, bob)
            cur.execute("SELECT count(*) FROM checkpoints WHERE thread_id = %s", (thread,))
            assert cur.fetchone()[0] == 0
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute(
                    "INSERT INTO checkpoints (thread_id, checkpoint_id, checkpoint) VALUES (%s, 'c2', '{}')",
                    (thread,),
                )
        conn.rollback()

        with conn.cursor() as cur:
            as_user(cur, alice)
            cur.execute("SELECT count(*) FROM checkpoints WHERE thread_id = %s", (thread,))
            assert cur.fetchone()[0] == 1
            cur.execute("DELETE FROM checkpoints WHERE thread_id = %s", (thread,))
        conn.commit()


def test_plan_changes_are_private(two_users):
    """Re-plan proposals (with or without a goal) are visible only to the user who asked."""
    alice, bob = two_users
    with connect() as conn:
        with conn.cursor() as cur:
            as_user(cur, alice)
            cur.execute(
                "INSERT INTO plan_changes (requested_by, reason) VALUES (%s, 'test') RETURNING id", (alice,)
            )
            change_id = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM plan_changes WHERE id = %s", (change_id,))
            assert cur.fetchone()[0] == 1
        with conn.cursor() as cur:
            as_user(cur, bob)
            cur.execute("SELECT count(*) FROM plan_changes WHERE id = %s", (change_id,))
            assert cur.fetchone()[0] == 0
            cur.execute("UPDATE plan_changes SET status = 'applied' WHERE id = %s", (change_id,))
            assert cur.rowcount == 0
        conn.rollback()
