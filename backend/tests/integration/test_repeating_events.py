"""
Repeating events on a real database: delete or move ONE occurrence, move or delete ALL of them.

Runs calendar_service as the `pilot_app` role with row-level security, inside ONE transaction that is
rolled back at the end, so nothing is left behind.
Skipped when no database is configured (tests/integration/db_target.py).
"""

import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailedError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.schemas.event_schemas import EventCreate, EventUpdate
from app.services import calendar_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)


@pytest.fixture()
def ctx():
    url = (DB_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as db:
        db.execute(text("SET LOCAL ROLE pilot_app"))
        user_id = get_or_create_user_id(db, f"test|repeat-{uuid.uuid4().hex[:8]}", None, "Repeat")
        set_current_user(db, user_id)
        yield UserContext(db=db, user_id=user_id)
        db.rollback()
    engine.dispose()


def _next_monday(ctx: UserContext) -> datetime:
    today = ctx.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=7 - today.weekday())


def _college(ctx: UserContext) -> list:
    monday = _next_monday(ctx)
    week = calendar_service.list_calendar(ctx, monday, monday + timedelta(days=7))
    return [i for i in week if i.item_type == "event" and i.title == "College"]


def test_one_occurrence_and_the_whole_series(ctx):
    monday = _next_monday(ctx)
    created = calendar_service.add_event(
        ctx,
        EventCreate(
            title="College",
            starts_at=monday.replace(hour=9),
            ends_at=monday.replace(hour=16),
            recurrence="FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR",
        ),
    )
    event_id = created.event.id
    assert len(_college(ctx)) == 5

    # Delete only Tuesday.
    tuesday = monday + timedelta(days=1)
    calendar_service.delete_event(ctx, event_id, tuesday.replace(hour=9), "this")
    items = _college(ctx)
    assert len(items) == 4 and all(i.starts_at.date() != tuesday.date() for i in items)

    # Move only Wednesday to the evening: a one-off copy appears, the series skips Wednesday.
    wednesday = monday + timedelta(days=2)
    calendar_service.update_event(
        ctx,
        event_id,
        EventUpdate(
            starts_at=wednesday.replace(hour=17),
            ends_at=wednesday.replace(hour=18),
            occurrence_start=wednesday.replace(hour=9),
            scope="this",
        ),
    )
    items = _college(ctx)
    wed = [i for i in items if i.starts_at.astimezone(ctx.tz).date() == wednesday.date()]
    assert len(wed) == 1 and not wed[0].recurring and wed[0].starts_at.astimezone(ctx.tz).hour == 17

    # Move ALL of them (dragging Thursday) to 10:00-15:00: the skipped days stay skipped.
    thursday = monday + timedelta(days=3)
    calendar_service.update_event(
        ctx,
        event_id,
        EventUpdate(
            starts_at=thursday.replace(hour=10),
            ends_at=thursday.replace(hour=15),
            occurrence_start=thursday.replace(hour=9),
            scope="all",
        ),
    )
    series = [i for i in _college(ctx) if i.recurring]
    assert [i.starts_at.astimezone(ctx.tz).weekday() for i in series] == [0, 3, 4]  # Mon, Thu, Fri
    assert all(i.starts_at.astimezone(ctx.tz).hour == 10 for i in series)
    assert all(i.ends_at - i.starts_at == timedelta(hours=5) for i in series)

    # Moving ALL of them to another day is refused (the rule decides the days).
    with pytest.raises(ValidationFailedError):
        calendar_service.update_event(
            ctx,
            event_id,
            EventUpdate(
                starts_at=(thursday + timedelta(days=1)).replace(hour=10),
                ends_at=(thursday + timedelta(days=1)).replace(hour=15),
                occurrence_start=thursday.replace(hour=10),
                scope="all",
            ),
        )

    # A time that is not one of its occurrences is refused.
    with pytest.raises(ValidationFailedError):
        calendar_service.delete_event(ctx, event_id, thursday.replace(hour=11), "this")

    # Delete them all: only the one-off Wednesday copy is left.
    calendar_service.delete_event(ctx, event_id, None, "all")
    left = _college(ctx)
    assert len(left) == 1 and not left[0].recurring
