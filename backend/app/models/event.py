"""
event.py — The `events` table: everything on the calendar that is not a planned work session.

Called by: repositories/event_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_event_routes.py

Examples: "Meet a friend" (fixed), "College 9-4 every weekday" (fixed, recurring),
"Gym" (flexible: AIm may suggest moving it). `recurrence` is an RFC 5545 RRULE string,
e.g. "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", expanded with python-dateutil when needed.
`skipped_starts` lists occurrences that were deleted or moved on their own (migration 0003).
This replaces the old code that inserted ~2,500 fixed rows on every home page visit.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class EventKind(StrEnum):
    FIXED = "fixed"  # never moved by AIm
    FLEXIBLE = "flexible"  # AIm may propose moving it


class EventSource(StrEnum):
    MANUAL = "manual"
    CHAT = "chat"
    GOOGLE = "google"


class Event(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "events"
    __table_args__ = (CheckConstraint("ends_at > starts_at", name="ck_events_end_after_start"),)

    space_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("spaces.id", ondelete="CASCADE")
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(300))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(16), default=EventKind.FIXED)
    recurrence: Mapped[str | None] = mapped_column(String(300))
    skipped_starts: Mapped[list[datetime]] = mapped_column(
        ARRAY(DateTime(timezone=True)), default=list, server_default="{}"
    )
    source: Mapped[str] = mapped_column(String(16), default=EventSource.MANUAL)
