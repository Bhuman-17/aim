"""
progress_repository.py — The steps and work sessions behind the Progress screen, for several goals at once.

Called by: services/progress_service.py
Calls:     SQLAlchemy, models/step.py, models/work_session.py
Tested in: tests/integration/test_progress.py (needs TEST_DB_OWNER_URL)

Two queries for all goals (not two per goal). Row-level security limits both to goals in the
user's spaces.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.step import Step
from app.models.work_session import WorkSession


@dataclass(frozen=True)
class StepRow:
    goal_id: uuid.UUID
    position: int
    title: str
    est_minutes: int


@dataclass(frozen=True)
class SessionRow:
    goal_id: uuid.UUID
    step_position: int
    starts_at: datetime
    ends_at: datetime
    status: str
    actual_minutes: int | None


def list_steps(db: Session, goal_ids: list[uuid.UUID]) -> list[StepRow]:
    if not goal_ids:
        return []
    query = (
        select(Step.goal_id, Step.position, Step.title, Step.est_minutes)
        .where(Step.goal_id.in_(goal_ids))
        .order_by(Step.goal_id, Step.position)
    )
    return [StepRow(*row) for row in db.execute(query).all()]


def list_sessions(db: Session, goal_ids: list[uuid.UUID]) -> list[SessionRow]:
    if not goal_ids:
        return []
    query = (
        select(
            Step.goal_id,
            Step.position,
            WorkSession.starts_at,
            WorkSession.ends_at,
            WorkSession.status,
            WorkSession.actual_minutes,
        )
        .join(Step, Step.id == WorkSession.step_id)
        .where(Step.goal_id.in_(goal_ids))
        .order_by(WorkSession.starts_at)
    )
    return [SessionRow(*row) for row in db.execute(query).all()]
