"""
test_autonomy.py — Autopilot on a real database (migration 0012):
  - a clash with a 30-minute session: moved at once, one notification, Undo puts it back;
  - a clash with a 60-minute session: still proposed (Autopilot only moves small sessions);
  - co-pilot always proposes; notifications are private and can be marked read.

Called by: pytest (integration; skipped without a database or before 0012 is applied)
Calls:     services/calendar_service.py, services/replan_service.py, services/notification_service.py
Tested in: this file

One transaction as pilot_app (row-level security on), rolled back at the end.
"""

import uuid
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.models.work_session import WorkSession
from app.repositories import user_repository
from app.schemas.event_schemas import EventCreate
from app.services import calendar_service, notification_service, replan_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON
from tests.integration.test_replan_flow import _plan, _tomorrow

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)


@pytest.fixture()
def db():
    engine = create_engine((OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1))
    add_connect_retry(engine)
    with Session(engine) as session:
        at = session.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if (at or "") < "0012":
            pytest.skip("the database is not at migration 0012 yet")
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def user(db: Session, autonomy: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|autonomy-{uuid.uuid4().hex[:8]}", None, "Auto")
    set_current_user(db, user_id)
    prefs = user_repository.get_preferences(db, user_id)
    assert prefs is not None
    prefs.day_start, prefs.day_end, prefs.work_weekdays = time(6, 30), time(23, 0), list(range(7))
    prefs.max_sessions_per_day, prefs.autonomy = 3, autonomy
    db.flush()
    return UserContext(db=db, user_id=user_id)


def _resize(db: Session, session: WorkSession, minutes: int) -> None:
    session.ends_at = session.starts_at + timedelta(minutes=minutes)
    db.flush()


def _busy(ctx: UserContext, start: datetime, minutes: int):
    return calendar_service.add_event(
        ctx, EventCreate(title="Busy", starts_at=start, ends_at=start + timedelta(minutes=minutes))
    ).plan_change


def test_autopilot_moves_a_small_session_notifies_and_undo_restores(db: Session) -> None:
    ctx = user(db, "autopilot")
    (session,) = _plan(ctx, [_tomorrow(ctx, 18)])
    _resize(db, session, 30)
    original = (session.starts_at, session.ends_at)

    change = _busy(ctx, _tomorrow(ctx, 18), 15)
    assert change is not None and change.status == "applied"
    db.refresh(session)
    assert session.starts_at != original[0]

    notes = notification_service.list_notifications(ctx)
    assert notes.unread == 1 and notes.items[0].plan_change_id == change.id
    assert notes.items[0].title.startswith("Autopilot moved")

    replan_service.undo(ctx, change.id)
    db.refresh(session)
    assert (session.starts_at, session.ends_at) == original
    assert notification_service.mark_read(ctx).unread == 0


def test_autopilot_still_asks_for_a_big_session(db: Session) -> None:
    ctx = user(db, "autopilot")
    _plan(ctx, [_tomorrow(ctx, 18)])  # 60 minutes
    change = _busy(ctx, _tomorrow(ctx, 18), 15)
    assert change is not None and change.status == "proposed"
    assert notification_service.list_notifications(ctx).items == []


def test_copilot_proposes_even_small_moves(db: Session) -> None:
    ctx = user(db, "copilot")
    (session,) = _plan(ctx, [_tomorrow(ctx, 18)])
    _resize(db, session, 30)
    change = _busy(ctx, _tomorrow(ctx, 18), 15)
    assert change is not None and change.status == "proposed"
