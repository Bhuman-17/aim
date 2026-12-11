"""
goal_schemas.py — The shapes of goal data going in and out of the API.

Called by: api/routes/goal_routes.py
Calls:     pydantic, and the enums defined next to the skills/models
Tested in: tests/unit/schemas/test_goal_schemas.py

Pydantic rejects bad input before any of our code runs: an unknown goal type,
a priority of "urgent!!", or a missing deadline all become a clear 422 error.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.models.goal import GoalType
from app.schemas.chat_schemas import BudgetOut, LinkOut
from app.skills.priority_score import Importance, Priority


class GoalCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    goal_type: GoalType
    deadline: AwareDatetime  # must include a time zone, like every datetime in the API
    priority: Priority = Priority.MEDIUM
    importance: Importance = Importance.NORMAL
    space_id: uuid.UUID | None = None  # None = the user's personal space


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    space_id: uuid.UUID
    goal_type: str | None
    domain: str | None
    plan_shape: str
    title: str
    deadline: datetime
    priority: str
    importance: str
    priority_score: int | None
    status: str
    created_at: datetime
    links: list[LinkOut] = Field(default_factory=list)  # "Book and do", saved on approve
    budget: BudgetOut | None = None
    area: str | None = None  # office | learning | travel | fitness | family | personal (skills/life_areas.py)


class GoalAreaIn(BaseModel):
    area: Literal["office", "learning", "travel", "fitness", "family", "personal"]


class GoalStepOut(BaseModel):
    """One step of a goal's plan, with its source (the Goal page)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    title: str
    description: str | None
    est_minutes: int
    status: str
    source_ref: dict[str, Any] | None


class GoalStepEditIn(BaseModel):
    """One step as the user wants it, in the new order. No id = a new step (then est_minutes is needed)."""

    id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=300)
    est_minutes: int | None = Field(default=None, ge=15, le=6000)


class GoalEditIn(BaseModel):
    """POST /goals/{id}/edits: what to change. Anything left out stays as it is."""

    title: str | None = Field(default=None, min_length=1, max_length=300)
    deadline: date | None = None
    hours_per_day: float | None = Field(default=None, ge=0.25, le=12)
    budget_total_inr: int | None = Field(default=None, ge=0, le=10**10)
    steps: list[GoalStepEditIn] | None = Field(default=None, min_length=1, max_length=40)


class RevisionSessionOut(BaseModel):
    step_title: str
    starts_at: datetime
    ends_at: datetime


class GoalRevisionOut(BaseModel):
    """A change to a booked plan: the preview (what changes, does it fit, the new sessions) and its state."""

    id: uuid.UUID
    goal_id: uuid.UUID
    source: str  # page | chat
    status: str  # proposed | applied | rejected | undone
    summary: list[str]
    fits: bool
    needed_minutes: int
    available_minutes: int
    leftover_minutes: int
    sessions: list[RevisionSessionOut]
    created_at: datetime
    can_undo: bool = False
