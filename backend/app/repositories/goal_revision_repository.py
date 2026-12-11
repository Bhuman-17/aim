"""
goal_revision_repository.py — SQL for changing a booked plan (migration 0017): revisions, and the goal's
steps and sessions they read and rewrite.

Called by: services/goal_edit_service.py
Calls:     SQLAlchemy, models/
Tested in: tests/integration/test_goal_edits.py

Row-level security limits every query to what the current user may see.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.goal_revision import GoalRevision
from app.models.step import Step
from app.models.work_session import WorkSession


def add(db: Session, revision: GoalRevision) -> GoalRevision:
    db.add(revision)
    db.flush()
    return revision


def get(db: Session, revision_id: uuid.UUID) -> GoalRevision | None:
    return db.get(GoalRevision, revision_id)


def list_for_goal(db: Session, goal_id: uuid.UUID, limit: int = 20) -> list[GoalRevision]:
    query = (
        select(GoalRevision)
        .where(GoalRevision.goal_id == goal_id)
        .order_by(GoalRevision.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(query))


def latest_applied(db: Session, goal_id: uuid.UUID) -> GoalRevision | None:
    query = (
        select(GoalRevision)
        .where(GoalRevision.goal_id == goal_id, GoalRevision.status == "applied")
        .order_by(GoalRevision.decided_at.desc())
        .limit(1)
    )
    return db.scalars(query).first()


def goal_sessions(db: Session, goal_id: uuid.UUID, user_id: uuid.UUID) -> list[WorkSession]:
    """Every session of this user on the goal's steps (any status), oldest first."""
    query = (
        select(WorkSession)
        .join(Step, Step.id == WorkSession.step_id)
        .where(Step.goal_id == goal_id, WorkSession.user_id == user_id)
        .order_by(WorkSession.starts_at)
    )
    return list(db.scalars(query))


def delete_sessions(db: Session, ids: list[uuid.UUID]) -> None:
    if ids:
        db.execute(delete(WorkSession).where(WorkSession.id.in_(ids)))


def delete_steps(db: Session, ids: list[uuid.UUID]) -> None:
    if ids:
        db.execute(delete(Step).where(Step.id.in_(ids)))
