"""
event_repository.py — All SQL about calendar events.

Called by: services/calendar_service.py
Calls:     SQLAlchemy, models/event.py
Tested in: tests/integration/test_repositories.py
"""

from __future__ import annotations

import uuid
from datetime import datetime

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


def delete_event(db: Session, event: Event) -> None:
    db.delete(event)
    db.flush()
