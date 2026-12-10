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
from datetime import datetime
from typing import Any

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
