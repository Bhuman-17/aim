"""
step_repository.py — SQL for a plan's pieces: the user's answers, steps and work sessions.

Called by: services/plan_service.py (booking an approved plan), services/goal_service.py (Goal page)
Calls:     SQLAlchemy
Tested in: tests/integration/test_plan_booking.py (needs TEST_DB_OWNER_URL)

Row-level security decides what is visible: steps follow their goal, sessions follow their step.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.goal import GoalAnswer
from app.models.step import Step
from app.models.work_session import WorkSession


def add_answers(db: Session, answers: list[GoalAnswer]) -> None:
    db.add_all(answers)
    db.flush()


def add_steps(db: Session, steps: list[Step]) -> list[Step]:
    db.add_all(steps)
    db.flush()  # fills in the ids, needed for prerequisites and sessions
    return steps


def add_sessions(db: Session, sessions: list[WorkSession]) -> None:
    db.add_all(sessions)
    db.flush()


def list_steps(db: Session, goal_id: uuid.UUID) -> list[Step]:
    """A goal's steps in plan order (the Goal page)."""
    return list(db.scalars(select(Step).where(Step.goal_id == goal_id).order_by(Step.position)))
