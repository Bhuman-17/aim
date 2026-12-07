"""
progress_schemas.py — What the Progress screen receives: per goal, cards, burndown, weeks and steps.

Called by: api/routes/progress_routes.py, services/progress_service.py (and the Ask box:
           InsightQuestionIn / InsightAnswerOut)
Calls:     pydantic
Tested in: tests/unit/services/test_progress_service.py
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class BurnPointOut(BaseModel):
    day: date
    ideal: int
    actual: int | None


class WeekOut(BaseModel):
    week_start: date
    planned: int
    actual: int


class StepProgressOut(BaseModel):
    position: int
    title: str
    est_minutes: int
    done_minutes: int
    percent: int


class GoalProgressOut(BaseModel):
    goal_id: uuid.UUID
    title: str
    domain: str | None
    plan_shape: str
    deadline: datetime
    total_minutes: int
    done_minutes: int
    left_minutes: int
    percent: int
    due_minutes: int
    pace: str  # not_started | on_track | ahead | behind | done
    sessions_done: int
    sessions_missed: int
    sessions_left: int
    next_session: datetime | None
    burndown: list[BurnPointOut]
    weeks: list[WeekOut]
    steps: list[StepProgressOut]


class ProgressOut(BaseModel):
    goals: list[GoalProgressOut]
    weeks: list[WeekOut]  # all goals together


class InsightQuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class InsightAnswerOut(BaseModel):
    answer: str
