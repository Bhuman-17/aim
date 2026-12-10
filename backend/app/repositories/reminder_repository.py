"""
reminder_repository.py — What the reminder job reads and writes (migration 0014).

Called by: services/reminder_service.py, jobs/reminders.py (reminder_user_ids)
Calls:     models/notification.py, models/work_session.py, models/step.py
Tested in: tests/integration/test_reminders.py

reminder_user_ids() is the only query that is not limited to one user: a SECURITY DEFINER function
that returns ids and nothing else. Everything after it runs per user, under row-level security.
add_if_new() relies on the unique (user_id, dedupe_key) index: the same reminder is never stored twice,
even when two app instances run the job at the same moment.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.step import Step
from app.models.work_session import WorkSession


def reminder_user_ids(db: Session) -> list[uuid.UUID]:
    return list(db.scalars(text("SELECT app_reminder_user_ids()")))


def planned_sessions(db: Session, user_id: uuid.UUID, start: datetime, end: datetime) -> list[Any]:
    """The user's own planned sessions starting in [start, end): id, step title, start, end."""
    query = (
        select(WorkSession.id, Step.title, WorkSession.starts_at, WorkSession.ends_at)
        .join(Step, Step.id == WorkSession.step_id)
        .where(
            WorkSession.user_id == user_id,
            WorkSession.status == "planned",
            WorkSession.starts_at >= start,
            WorkSession.starts_at < end,
        )
        .order_by(WorkSession.starts_at)
    )
    return list(db.execute(query))


def add_if_new(db: Session, notification: Notification) -> bool:
    """Insert unless this user already has a notification with the same dedupe key. True when added."""
    values = {
        "user_id": notification.user_id,
        "kind": notification.kind,
        "title": notification.title,
        "body": notification.body,
        "dedupe_key": notification.dedupe_key,
        "link": notification.link,
    }
    statement = (
        insert(Notification)
        .values(**values)
        .on_conflict_do_nothing(
            index_elements=["user_id", "dedupe_key"], index_where=text("dedupe_key IS NOT NULL")
        )
        .returning(Notification.id)
    )
    return db.execute(statement).first() is not None
