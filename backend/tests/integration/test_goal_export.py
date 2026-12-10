"""
test_goal_export.py — The Goal page's data on a real database: steps with sources, and the .ics export
holds only MY upcoming planned sessions of that goal (a stranger gets "not found").

Called by: pytest (integration; skipped without a database)
Calls:     services/goal_service.py
Tested in: this file

One transaction as pilot_app (row-level security on), rolled back at the end.
"""

import uuid

import pytest
from icalendar import Calendar
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.services import goal_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON
from tests.integration.test_replan_flow import _plan, _tomorrow

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)


@pytest.fixture()
def db():
    engine = create_engine((OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1))
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def user(db: Session, name: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|export-{name}-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    return UserContext(db=db, user_id=user_id)


def test_steps_and_ics_export(db: Session) -> None:
    ctx = user(db, "owner")
    sessions = _plan(ctx, [_tomorrow(ctx, 9), _tomorrow(ctx, 18)])
    sessions[1].status = "done"  # only planned sessions are exported
    db.flush()
    goal_id = db.execute(
        text("SELECT s.goal_id FROM steps s JOIN work_sessions w ON w.step_id = s.id WHERE w.id = :id"),
        {"id": sessions[0].id},
    ).scalar_one()

    steps = goal_service.list_steps(ctx, goal_id)
    assert [s.title for s in steps] == ["Read chapter 1"]

    name, body = goal_service.export_ics(ctx, goal_id, 30)
    assert name == "aim-replan-test.ics"
    events = Calendar.from_ical(body).walk("VEVENT")
    assert [str(e["uid"]) for e in events] == [f"{sessions[0].id}@aim"]
    assert events[0].decoded("dtstart") == sessions[0].starts_at
    assert len(events[0].walk("VALARM")) == 1

    stranger = user(db, "stranger")
    with pytest.raises(NotFoundError):
        goal_service.export_ics(stranger, goal_id, 0)
    with pytest.raises(NotFoundError):
        goal_service.list_steps(stranger, goal_id)
