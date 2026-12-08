"""
event_schemas.py — The shapes of calendar data going in and out of the API.

Called by: api/routes/event_routes.py, api/routes/calendar_routes.py
Calls:     pydantic
Tested in: tests/unit/schemas/test_event_schemas.py

Every datetime must include a time zone (e.g. "2026-12-12T17:00:00+05:30"), so
"5 pm" always means the same moment for the server, the database and the user.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.models.event import EventKind
from app.schemas.replan_schemas import PlanChangeOut


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    kind: EventKind = EventKind.FIXED
    recurrence: str | None = Field(
        default=None, max_length=300, examples=["FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"]
    )
    space_id: uuid.UUID | None = None  # None = the user's personal space

    @model_validator(mode="after")
    def end_after_start(self) -> EventCreate:
        if self.ends_at <= self.starts_at:
            raise ValueError("The event must end after it starts.")
        return self


class EventUpdate(BaseModel):
    """Every field optional: send only what changed (e.g. a drag on the calendar sends the times)."""

    title: str | None = Field(default=None, min_length=1, max_length=300)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    kind: EventKind | None = None
    recurrence: str | None = None
    # Repeating events: which occurrence was dragged, and whether to move only it or all of them.
    occurrence_start: AwareDatetime | None = None
    scope: Literal["this", "all"] = "all"


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    space_id: uuid.UUID
    title: str
    starts_at: datetime
    ends_at: datetime
    kind: str
    recurrence: str | None
    source: str


class ClashOut(BaseModel):
    """A planned session the new event clashes with (the plan change says what happens to it)."""

    session_id: str
    step_id: str
    starts_at: datetime
    ends_at: datetime
    action: str
    minutes_done: int


class EventCreatedOut(BaseModel):
    event: EventOut
    clashes: list[ClashOut]
    plan_change: PlanChangeOut | None = None  # how AIm re-plans around the clash (proposed or applied)


class CalendarItemOut(BaseModel):
    """One item for the calendar view: an event occurrence or a planned work session."""

    item_type: str  # "event" or "work_session"
    id: uuid.UUID
    title: str
    starts_at: datetime
    ends_at: datetime
    kind: str
    status: str | None = None
    recurring: bool = False  # an occurrence of a repeating event: edit the series, not this one
    is_pinned: bool = False  # a work session the user placed by hand: the re-planner leaves it
    goal_id: uuid.UUID | None = None  # work sessions only: the goal the session's step belongs to


class FreeSlotOut(BaseModel):
    starts_at: datetime
    ends_at: datetime
    minutes: int
