"""
work_session_repository.py — All SQL about planned work sessions.

Called by: services/calendar_service.py (Day 1), services/plan_service.py (Day 2),
           services/replan_service.py (Day 3), services/goal_service.py (.ics export)
Calls:     SQLAlchemy, models/work_session.py, models/step.py
Tested in: tests/integration/test_repositories.py
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.goal import Goal
from app.models.step import Step
from app.models.work_session import WorkSession, WorkSessionStatus


def list_sessions_with_titles(
    db: Session, user_id: uuid.UUID, range_start: datetime, range_end: datetime
) -> list[tuple[WorkSession, str, uuid.UUID]]:
    """This user's sessions overlapping the range, each with its step's title and goal id (calendar).

    Filtered by user, not only by row-level security: in a team goal, RLS lets every member see
    every session, but a teammate's session is not MY time.
    """
    query = (
        select(WorkSession, Step.title, Step.goal_id)
        .join(Step, Step.id == WorkSession.step_id)
        .where(
            WorkSession.user_id == user_id,
            WorkSession.starts_at < range_end,
            WorkSession.ends_at > range_start,
        )
        .order_by(WorkSession.starts_at)
    )
    return [(session, title, goal_id) for session, title, goal_id in db.execute(query).all()]


def list_planned_sessions(
    db: Session, user_id: uuid.UUID, range_start: datetime, range_end: datetime
) -> list[WorkSession]:
    """This user's planned sessions overlapping the range (their busy time)."""
    query = select(WorkSession).where(
        WorkSession.user_id == user_id,
        WorkSession.status == WorkSessionStatus.PLANNED,
        WorkSession.starts_at < range_end,
        WorkSession.ends_at > range_start,
    )
    return list(db.scalars(query))


def list_goal_sessions(
    db: Session, user_id: uuid.UUID, goal_id: uuid.UUID, after: datetime
) -> list[tuple[WorkSession, str]]:
    """This user's planned sessions of one goal ending after `after`, with step titles (.ics export)."""
    query = (
        select(WorkSession, Step.title)
        .join(Step, Step.id == WorkSession.step_id)
        .where(
            Step.goal_id == goal_id,
            WorkSession.user_id == user_id,
            WorkSession.status == WorkSessionStatus.PLANNED,
            WorkSession.ends_at > after,
        )
        .order_by(WorkSession.starts_at)
    )
    return [(session, title) for session, title in db.execute(query).all()]


@dataclass(frozen=True)
class SessionInPlan:
    """A planned session with its place in the plan (what the re-planner needs to keep order)."""

    session: WorkSession
    step_title: str
    position: int
    goal_id: uuid.UUID
    deadline: datetime


def list_open_sessions_in_plans(db: Session, user_id: uuid.UUID, after: datetime) -> list[SessionInPlan]:
    """This user's planned sessions that end after `after`, with step position and goal deadline."""
    query = (
        select(WorkSession, Step.title, Step.position, Goal.id, Goal.deadline)
        .join(Step, Step.id == WorkSession.step_id)
        .join(Goal, Goal.id == Step.goal_id)
        .where(
            WorkSession.user_id == user_id,
            WorkSession.status == WorkSessionStatus.PLANNED,
            WorkSession.ends_at > after,
        )
        .order_by(WorkSession.starts_at)
    )
    return [SessionInPlan(*row) for row in db.execute(query).all()]


def list_missed_sessions_in_plans(
    db: Session, user_id: uuid.UUID, since: datetime, until: datetime
) -> list[SessionInPlan]:
    """This user's sessions marked missed or partly done that started between `since` and `until`."""
    query = (
        select(WorkSession, Step.title, Step.position, Goal.id, Goal.deadline)
        .join(Step, Step.id == WorkSession.step_id)
        .join(Goal, Goal.id == Step.goal_id)
        .where(
            WorkSession.user_id == user_id,
            WorkSession.status.in_([WorkSessionStatus.MISSED, WorkSessionStatus.PARTIAL]),
            WorkSession.starts_at >= since,
            WorkSession.starts_at < until,
        )
        .order_by(WorkSession.starts_at)
    )
    return [SessionInPlan(*row) for row in db.execute(query).all()]


def get_session_in_plan(db: Session, session_id: uuid.UUID) -> SessionInPlan | None:
    query = (
        select(WorkSession, Step.title, Step.position, Goal.id, Goal.deadline)
        .join(Step, Step.id == WorkSession.step_id)
        .join(Goal, Goal.id == Step.goal_id)
        .where(WorkSession.id == session_id)
    )
    row = db.execute(query).first()
    return SessionInPlan(*row) if row else None


def get_sessions(db: Session, session_ids: list[uuid.UUID]) -> list[WorkSession]:
    return list(db.scalars(select(WorkSession).where(WorkSession.id.in_(session_ids))))


def add_sessions(db: Session, sessions: list[WorkSession]) -> list[WorkSession]:
    db.add_all(sessions)
    db.flush()
    return sessions


def delete_sessions(db: Session, session_ids: list[uuid.UUID]) -> None:
    if session_ids:
        db.execute(delete(WorkSession).where(WorkSession.id.in_(session_ids)))
        db.flush()


def first_starts_by_step(db: Session, goal_id: uuid.UUID) -> dict[uuid.UUID, datetime]:
    """When each step of a goal first starts (any status): the date of an itinerary's day card."""
    query = (
        select(WorkSession.step_id, func.min(WorkSession.starts_at))
        .join(Step, Step.id == WorkSession.step_id)
        .where(Step.goal_id == goal_id)
        .group_by(WorkSession.step_id)
    )
    return {step_id: starts for step_id, starts in db.execute(query).all()}
