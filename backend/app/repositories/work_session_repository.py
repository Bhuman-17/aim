"""
work_session_repository.py — All SQL about planned work sessions.

Called by: services/calendar_service.py (Day 1), services/plan_service.py (Day 2)
Calls:     SQLAlchemy, models/work_session.py, models/step.py
Tested in: tests/integration/test_repositories.py
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.step import Step
from app.models.work_session import WorkSession, WorkSessionStatus


def list_sessions_with_titles(
    db: Session, range_start: datetime, range_end: datetime
) -> list[tuple[WorkSession, str]]:
    """Sessions overlapping the range, each with its step's title (for the calendar)."""
    query = (
        select(WorkSession, Step.title)
        .join(Step, Step.id == WorkSession.step_id)
        .where(WorkSession.starts_at < range_end, WorkSession.ends_at > range_start)
        .order_by(WorkSession.starts_at)
    )
    return [(session, title) for session, title in db.execute(query).all()]


def list_planned_sessions(db: Session, range_start: datetime, range_end: datetime) -> list[WorkSession]:
    query = select(WorkSession).where(
        WorkSession.status == WorkSessionStatus.PLANNED,
        WorkSession.starts_at < range_end,
        WorkSession.ends_at > range_start,
    )
    return list(db.scalars(query))
