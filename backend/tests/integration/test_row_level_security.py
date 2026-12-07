"""
Row-level security tests: one user must never see or change another user's data.

Needs a real Postgres with migration 0001 applied. Set TEST_DB_OWNER_URL, e.g.
    TEST_DB_OWNER_URL=postgresql://pilot_owner@localhost:5432/pilot_test
The test switches to the `pilot_app` role inside each transaction, exactly like the app, and runs
each test in ONE transaction that is rolled back (it used to commit its test users and goals).
Skipped when no database is configured (tests/integration/db_target.py).
"""

import uuid

import pytest

from app.db.connect_retry import connect_with_retry
from tests.integration.db_target import OWNER_URL, SKIP_REASON

psycopg = pytest.importorskip("psycopg")
DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)


def connect(**kwargs):
    """psycopg.connect, retried on a Neon wake-up / DNS hiccup (like the app's own connections)."""
    return connect_with_retry(lambda: psycopg.connect(DB_URL, **kwargs), retry_on=(psycopg.OperationalError,))


def as_user(cur, user_id):
    """Like the app: the pilot_app role and app.user_id, both only for the current transaction."""
    cur.execute("SET LOCAL ROLE pilot_app")
    cur.execute("SELECT set_config('app.user_id', %s, true)", ("" if user_id is None else str(user_id),))


@pytest.fixture()
def conn():
    """ONE transaction for the whole test, rolled back at the end: nothing is left in the database.
    Expected failures run inside a savepoint (conn.transaction()) so the test can go on."""
    with connect(autocommit=False) as connection:
        yield connection
        connection.rollback()


@pytest.fixture()
def two_users(conn):
    suffix = uuid.uuid4().hex[:8]
    with conn.cursor() as cur:
        as_user(cur, None)
        cur.execute("SELECT app_get_or_create_user(%s, NULL, 'Alice')", (f"test|alice-{suffix}",))
        alice = cur.fetchone()[0]
        cur.execute("SELECT app_get_or_create_user(%s, NULL, 'Bob')", (f"test|bob-{suffix}",))
        bob = cur.fetchone()[0]
    return alice, bob


def test_no_user_set_sees_nothing(conn, two_users):
    with conn.cursor() as cur:
        as_user(cur, None)
        cur.execute("SELECT count(*) FROM users")
        assert cur.fetchone()[0] == 0


def test_users_cannot_see_or_change_each_others_goals(conn, two_users):
    alice, bob = two_users
    with conn.cursor() as cur:
        as_user(cur, alice)
        cur.execute("SELECT id FROM spaces WHERE kind = 'personal'")
        alice_space = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO goals (space_id, created_by, goal_type, title, deadline) "
            "VALUES (%s, %s, 'project', 'Agentic RAG', now() + interval '30 days')",
            (alice_space, alice),
        )

        as_user(cur, bob)
        cur.execute("SELECT count(*) FROM goals WHERE space_id = %s", (alice_space,))
        assert cur.fetchone()[0] == 0
        cur.execute("UPDATE goals SET title = 'changed by bob' WHERE space_id = %s", (alice_space,))
        assert cur.rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            cur.execute(
                "INSERT INTO goals (space_id, created_by, goal_type, title, deadline) "
                "VALUES (%s, %s, 'project', 'Hijack', now())",
                (alice_space, bob),
            )

        as_user(cur, alice)  # Alice's goal is untouched
        cur.execute("SELECT title FROM goals WHERE space_id = %s", (alice_space,))
        assert [r[0] for r in cur.fetchall()] == ["Agentic RAG"]


def test_chat_threads_are_private(conn, two_users):
    """Conversation memory (LangGraph checkpoints) follows the same rule: own threads only."""
    alice, bob = two_users
    thread = f"{alice}:{uuid.uuid4()}"
    with conn.cursor() as cur:
        as_user(cur, alice)
        cur.execute(
            "INSERT INTO checkpoints (thread_id, checkpoint_id, checkpoint) VALUES (%s, 'c1', '{}')",
            (thread,),
        )

        as_user(cur, bob)
        cur.execute("SELECT count(*) FROM checkpoints WHERE thread_id = %s", (thread,))
        assert cur.fetchone()[0] == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            cur.execute(
                "INSERT INTO checkpoints (thread_id, checkpoint_id, checkpoint) VALUES (%s, 'c2', '{}')",
                (thread,),
            )

        as_user(cur, alice)
        cur.execute("SELECT count(*) FROM checkpoints WHERE thread_id = %s", (thread,))
        assert cur.fetchone()[0] == 1


def test_plan_changes_are_private(conn, two_users):
    """Re-plan proposals (with or without a goal) are visible only to the user who asked."""
    alice, bob = two_users
    with conn.cursor() as cur:
        as_user(cur, alice)
        cur.execute(
            "INSERT INTO plan_changes (requested_by, reason) VALUES (%s, 'test') RETURNING id", (alice,)
        )
        change_id = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM plan_changes WHERE id = %s", (change_id,))
        assert cur.fetchone()[0] == 1

        as_user(cur, bob)
        cur.execute("SELECT count(*) FROM plan_changes WHERE id = %s", (change_id,))
        assert cur.fetchone()[0] == 0
        cur.execute("UPDATE plan_changes SET status = 'applied' WHERE id = %s", (change_id,))
        assert cur.rowcount == 0
