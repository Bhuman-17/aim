"""
step_repository.py — SQL for a plan's pieces: the user's answers, steps and work sessions.

Called by: services/plan_service.py (booking an approved plan)
Calls:     SQLAlchemy
Tested in: tests/integration/test_plan_booking.py (needs TEST_DB_OWNER_URL)

Row-level security decides what is visible: steps follow their goal, sessions follow their step.
"""

from __future__ import annotations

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
