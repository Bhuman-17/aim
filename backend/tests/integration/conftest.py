"""
conftest.py — Integration-test guard: the tests must leave the shared database exactly as they found it.

Called by: pytest (tests/integration/*).  Calls: tests/integration/db_target.py, psycopg.
Tested in: every integration run (fails the session if test data is left behind).
Also `teams_enabled`: switches Teams on for the Teams tests (hidden by default in v2).

Before and after the whole session it counts, as the owner role, rows that only tests create:
users whose auth_sub starts with "test|" and the goals, events, plan changes and invitations of those
users. Any increase fails the run with the table names (never row contents).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests.integration.db_target import OWNER_URL

COUNTS = {
    "users": "SELECT count(*) FROM users WHERE auth_sub LIKE 'test|%'",
    "goals": "SELECT count(*) FROM goals g JOIN users u ON u.id = g.created_by "
    "WHERE u.auth_sub LIKE 'test|%'",
    "events": "SELECT count(*) FROM events e JOIN users u ON u.id = e.owner_id "
    "WHERE u.auth_sub LIKE 'test|%'",
    "plan_changes": "SELECT count(*) FROM plan_changes p JOIN users u ON u.id = p.requested_by "
    "WHERE u.auth_sub LIKE 'test|%'",
    "invitations": "SELECT count(*) FROM invitations i JOIN users u ON u.id = i.invited_by "
    "WHERE u.auth_sub LIKE 'test|%'",
}


def _counts() -> dict[str, int]:
    from app.db.connect_retry import connect_psycopg

    assert OWNER_URL
    with connect_psycopg(OWNER_URL) as conn:
        with conn.cursor() as cur:
            out = {}
            for name, sql in COUNTS.items():
                cur.execute(sql)
                row = cur.fetchone()
                out[name] = int(row[0]) if row else 0
        conn.rollback()
    return out


@pytest.fixture(scope="session", autouse=True)
def leaves_no_test_data() -> Iterator[None]:
    if not OWNER_URL:
        yield
        return
    before = _counts()
    yield
    after = _counts()
    grown = [name for name in COUNTS if after[name] > before[name]]
    assert not grown, f"integration tests left test data behind in: {', '.join(grown)}"


@pytest.fixture()
def teams_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """Teams are hidden by default in v2 (TEAMS_ENABLED=false -> 404); the Teams tests switch them on."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "teams_enabled", True)
