"""
event_repository.py — All SQL about calendar events.

Called by: services/calendar_service.py, services/trip_service.py
Calls:     SQLAlchemy, models/event.py
Tested in: tests/integration/test_repositories.py
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.event import Event


def add_event(db: Session, event: Event) -> Event:
    db.add(event)
    db.flush()
    db.refresh(event)
    return event


def get_event(db: Session, event_id: uuid.UUID) -> Event | None:
    return db.get(Event, event_id)


def list_events_touching(db: Session, range_start: datetime, range_end: datetime) -> list[Event]:
    """
    One-off events overlapping the range, plus every recurring event that started before the
    range ends (recurring ones are expanded later by skills/recurrence.py).
    """
    query = select(Event).where(
        Event.starts_at < range_end,
        or_(Event.recurrence.is_not(None), Event.ends_at > range_start),
    )
    return list(db.scalars(query))


def first_starts_by_title(
    db: Session, owner_id: uuid.UUID, titles: list[str], around: datetime, within_days: int = 45
) -> dict[str, datetime]:
    """{title: start} of my events with exactly these titles near a date; the one closest to it wins."""
    margin = timedelta(days=within_days)
    query = select(Event.title, Event.starts_at).where(
        Event.owner_id == owner_id,
        Event.title.in_(titles),
        Event.starts_at.between(around - margin, around + margin),
    )
    found: dict[str, datetime] = {}
    for title, starts in db.execute(query).all():
        if title not in found or abs(starts - around) < abs(found[title] - around):
            found[title] = starts
    return found


def delete_event(db: Session, event: Event) -> None:
    db.delete(event)
    db.flush()
