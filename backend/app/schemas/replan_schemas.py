"""
replan_schemas.py — The shapes of re-plan proposals and work-session updates in the API.

Called by: api/routes/plan_change_routes.py, api/routes/session_routes.py, schemas/event_schemas.py
Calls:     pydantic
Tested in: tests/unit/services/test_replan_service.py

A plan change lists, per affected session, what it was (`before`), the part that stays (`kept`),
where the rest goes (`new`) and any minutes that couldn't be fitted (`unplaced_minutes`).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class TimeRange(BaseModel):
    starts_at: datetime
    ends_at: datetime


class PlanChangeItem(BaseModel):
    session_id: str
    title: str
    action: str  # move | shorten | keep | rebook
    before: TimeRange
    kept: TimeRange | None = None
    new: list[TimeRange] = []
    minutes_done: int = 0
    unplaced_minutes: int = 0
    order_relaxed: bool = False  # it now comes after the next step starts (replanner rule 3c)


class PlanChangeOut(BaseModel):
    id: uuid.UUID
    status: str  # proposed | applied | rejected | undone
    reason: str
    items: list[PlanChangeItem]
    fits: bool
    leftover_minutes: int
    created_at: datetime | None = None  # when it was proposed (the plan page's Changes tab)


class WorkSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    status: str
    actual_minutes: int | None
    is_pinned: bool


class SessionMark(BaseModel):
    """Done / partly done / missed. `actual_minutes` is required for partial."""

    status: Literal["done", "partial", "missed"]
    actual_minutes: int | None = Field(default=None, ge=0, le=24 * 60)

    @model_validator(mode="after")
    def partial_needs_minutes(self) -> SessionMark:
        if self.status == "partial" and self.actual_minutes is None:
            raise ValueError("Say how many minutes you did.")
        return self


class SessionMove(BaseModel):
    """A drag or resize on the calendar."""

    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @model_validator(mode="after")
    def end_after_start(self) -> SessionMove:
        if self.ends_at <= self.starts_at:
            raise ValueError("The session must end after it starts.")
        return self


class SessionUpdatedOut(BaseModel):
    session: WorkSessionOut
    plan_change: PlanChangeOut | None = None
