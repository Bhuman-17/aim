# ruff: noqa: E501  (long lines are SQL text, kept on one line so each statement reads whole)
"""
test_data_report.py — DRY RUN ONLY: lists the old test data in the development database (aim-dev) with
row counts, and prints the DELETE statements a later clean-up WOULD run, for a person to review.

    cd backend && uv run python scripts/test_data_report.py

It never changes anything: the whole run is one READ ONLY transaction (Postgres refuses any write in
it), and this file contains no code that executes a DELETE. The statements it prints are text.

What counts as test data:
  1. every user whose auth_sub starts with "test|" (left behind by early test runs), and everything
     they own: spaces, memberships, preferences, goals with their steps / sessions / answers / plan
     changes, events, notes with their chunks, invitations, chat threads (thread id starts with the
     user's id);
  2. goals titled exactly "Smoke test goal", with their steps, sessions, answers and plan changes;
  3. events titled exactly "Smoke class".
Protected, whatever the rules above say: the goals whose titles start with "Beginner 8-Week
Couch-to-5K" or "Conservative GATE CSE qualifying plan", everything under them (steps, sessions,
answers, plan changes, notes attached to them) and the person who owns them (their user row,
personal space, preferences). If any candidate row is protected, the script says so and stops.

Connects with DB_MIGRATION_URL (the owner role: the report must see every user's rows; RLS would hide
them from pilot_app). The URL is never printed, nor any email address.

Called by: a person, by hand.  Calls: app/core/config.py, psycopg.
Tested in: run by hand against aim-dev on 8 Dec 2026 (docs/QA_STATUS.md has the output).
"""

from __future__ import annotations

import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports when run as a file

from app.core.config import get_settings  # noqa: E402

PROTECTED_TITLES = ("Beginner 8-Week Couch-to-5K%", "Conservative GATE CSE qualifying plan%")
SMOKE_GOAL = "Smoke test goal"
SMOKE_EVENT = "Smoke class"

# The id lists, as CTEs put in front of every query (a read-only transaction can't create even TEMP
# tables). Each query below reads them as if they were tables.
CTES = f"""
WITH protected_goals AS (
    SELECT id, created_by FROM goals
     WHERE title LIKE '{PROTECTED_TITLES[0]}' OR title LIKE '{PROTECTED_TITLES[1]}'
), protected_users AS (SELECT DISTINCT created_by AS id FROM protected_goals),
test_users AS (SELECT id FROM users WHERE auth_sub LIKE 'test|%'),
doomed_goals AS (
    SELECT id FROM goals
     WHERE created_by IN (SELECT id FROM test_users) OR title = '{SMOKE_GOAL}'
)
"""

# (label, count query, the DELETE a clean-up would run). Order = a safe delete order (children first).
PLAN: list[tuple[str, str, str]] = [
    (
        "work sessions (on doomed goals, or by test users)",
        "SELECT count(*) FROM work_sessions WHERE user_id IN (SELECT id FROM test_users) "
        "OR step_id IN (SELECT id FROM steps WHERE goal_id IN (SELECT id FROM doomed_goals))",
        "DELETE FROM work_sessions WHERE user_id IN (<test users>) OR step_id IN (SELECT id FROM steps WHERE goal_id IN (<doomed goals>));",
    ),
    (
        "plan changes",
        "SELECT count(*) FROM plan_changes WHERE goal_id IN (SELECT id FROM doomed_goals) "
        "OR requested_by IN (SELECT id FROM test_users)",
        "DELETE FROM plan_changes WHERE goal_id IN (<doomed goals>) OR requested_by IN (<test users>);",
    ),
    (
        "goal answers",
        "SELECT count(*) FROM goal_answers WHERE goal_id IN (SELECT id FROM doomed_goals)",
        "DELETE FROM goal_answers WHERE goal_id IN (<doomed goals>);",
    ),
    (
        "steps",
        "SELECT count(*) FROM steps WHERE goal_id IN (SELECT id FROM doomed_goals)",
        "DELETE FROM steps WHERE goal_id IN (<doomed goals>);",
    ),
    (
        "goals: 'Smoke test goal'",
        f"SELECT count(*) FROM goals WHERE title = '{SMOKE_GOAL}'",
        f"DELETE FROM goals WHERE title = '{SMOKE_GOAL}';",
    ),
    (
        "goals: owned by test users",
        "SELECT count(*) FROM goals WHERE created_by IN (SELECT id FROM test_users)",
        "DELETE FROM goals WHERE created_by IN (<test users>);",
    ),
    (
        "events: 'Smoke class'",
        f"SELECT count(*) FROM events WHERE title = '{SMOKE_EVENT}'",
        f"DELETE FROM events WHERE title = '{SMOKE_EVENT}';",
    ),
    (
        "events: owned by test users",
        "SELECT count(*) FROM events WHERE owner_id IN (SELECT id FROM test_users)",
        "DELETE FROM events WHERE owner_id IN (<test users>);",
    ),
    (
        "chunks (of test users' notes)",
        "SELECT count(*) FROM chunks WHERE document_id IN "
        "(SELECT id FROM documents WHERE owner_id IN (SELECT id FROM test_users))",
        "DELETE FROM chunks WHERE document_id IN (SELECT id FROM documents WHERE owner_id IN (<test users>));",
    ),
    (
        "notes (documents) of test users",
        "SELECT count(*) FROM documents WHERE owner_id IN (SELECT id FROM test_users)",
        "DELETE FROM documents WHERE owner_id IN (<test users>);",
    ),
    (
        "invitations sent or accepted by test users",
        "SELECT count(*) FROM invitations WHERE invited_by IN (SELECT id FROM test_users) "
        "OR accepted_by IN (SELECT id FROM test_users)",
        "DELETE FROM invitations WHERE invited_by IN (<test users>) OR accepted_by IN (<test users>);",
    ),
    (
        "chat checkpoints of test users",
        "SELECT count(*) FROM checkpoints WHERE split_part(thread_id, ':', 1) IN (SELECT id::text FROM test_users)",
        "DELETE FROM checkpoints / checkpoint_blobs / checkpoint_writes WHERE split_part(thread_id, ':', 1) IN (<test users>);",
    ),
    (
        "memberships of test users",
        "SELECT count(*) FROM memberships WHERE user_id IN (SELECT id FROM test_users)",
        "DELETE FROM memberships WHERE user_id IN (<test users>);",
    ),
    (
        "spaces owned by test users",
        "SELECT count(*) FROM spaces WHERE owner_id IN (SELECT id FROM test_users)",
        "DELETE FROM spaces WHERE owner_id IN (<test users>);",
    ),
    (
        "preferences of test users",
        "SELECT count(*) FROM preferences WHERE user_id IN (SELECT id FROM test_users)",
        "DELETE FROM preferences WHERE user_id IN (<test users>);",
    ),
    (
        "users: auth_sub 'test|...'",
        "SELECT count(*) FROM test_users",
        "DELETE FROM users WHERE auth_sub LIKE 'test|%';",
    ),
]

# Each must be 0, or the report stops: a candidate row would touch something protected.
OVERLAP_CHECKS = {
    "protected goals among the candidates": "SELECT count(*) FROM protected_goals WHERE id IN (SELECT id FROM doomed_goals)",
    "protected users among the test users": "SELECT count(*) FROM protected_users WHERE id IN (SELECT id FROM test_users)",
    "notes attached to protected goals owned by test users": "SELECT count(*) FROM documents WHERE goal_id IN (SELECT id FROM protected_goals) "
    "AND owner_id IN (SELECT id FROM test_users)",
    "sessions under protected goals done by test users": "SELECT count(*) FROM work_sessions ws JOIN steps s ON s.id = ws.step_id "
    "WHERE s.goal_id IN (SELECT id FROM protected_goals) AND ws.user_id IN (SELECT id FROM test_users)",
}

PROTECTED_COUNTS = {
    "goals": "SELECT count(*) FROM protected_goals",
    "steps": "SELECT count(*) FROM steps WHERE goal_id IN (SELECT id FROM protected_goals)",
    "work sessions": "SELECT count(*) FROM work_sessions ws JOIN steps s ON s.id = ws.step_id "
    "WHERE s.goal_id IN (SELECT id FROM protected_goals)",
    "owner users": "SELECT count(*) FROM protected_users",
}


def main() -> int:
    url = get_settings().db_migration_url.replace("postgresql+psycopg://", "postgresql://", 1)
    if not url:
        print("DB_MIGRATION_URL is not set.")
        return 2
    with psycopg.connect(url, connect_timeout=15) as conn:
        conn.execute("SET TRANSACTION READ ONLY")  # Postgres now refuses any write in this run
        count = lambda sql: int(conn.execute(CTES + sql).fetchone()[0])  # noqa: E731

        print("DRY RUN: nothing is deleted. Read-only transaction on the development database.\n")
        print("Protected (never touched):")
        for label, sql in PROTECTED_COUNTS.items():
            print(f"  {label:<14} {count(sql):>6}")

        problems = {label: n for label, sql in OVERLAP_CHECKS.items() if (n := count(sql))}
        if problems:
            print("\nSTOP: some candidates touch protected data:")
            for label, n in problems.items():
                print(f"  {label}: {n}")
            conn.rollback()
            return 1
        print("  (checked: no candidate row touches them)\n")

        print("Would delete, in this order:")
        total = 0
        for label, sql, _ in PLAN:
            n = count(sql)
            total += n
            print(f"  {n:>6}  {label}")
        print(f"  {total:>6}  rows in all\n")

        print("Statements a clean-up would run (text only, NOT executed; review before using):")
        print("  <test users>  = SELECT id FROM users WHERE auth_sub LIKE 'test|%'")
        print(
            f"  <doomed goals> = goals of <test users>, or titled '{SMOKE_GOAL}'; never the protected goals"
        )
        for _, _, delete in PLAN:
            print(f"  {delete}")
        conn.rollback()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
