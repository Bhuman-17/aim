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
    area: str | None = None  # life area (skills/life_areas.py)
    start: date | None = None  # the plan's first day (the ideal line starts here)
    forecast_finish: date | None = None  # at the pace so far; None before any work or when done


class AreaWeekOut(BaseModel):
    area: str
    planned_minutes: int
    done_minutes: int
    due_minutes: int


class BalanceOut(BaseModel):
    """One area takes most of the week while another slips (skills/life_areas.balance_warning)."""

    busy_area: str
    busy_share: int
    slipping_area: str
    slipping_done: int
    slipping_due: int
    can_fix: bool  # there is missed work in the slipping area that a preview can re-book


class DayOut(BaseModel):
    day: date
    minutes: int


class ProgressOut(BaseModel):
    goals: list[GoalProgressOut]
    weeks: list[WeekOut]  # all goals together
    areas: list[AreaWeekOut] = Field(default_factory=list)  # this week, per life area
    balance: BalanceOut | None = None
    days: list[DayOut] = Field(default_factory=list)  # last 12 weeks, minutes done per day
    streak: int = 0  # days in a row with work done


class InsightQuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class InsightAnswerOut(BaseModel):
    answer: str
