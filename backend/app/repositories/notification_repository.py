"""
notification_repository.py — Reads and writes `notifications` (migration 0012).

Called by: services/replan_service.py (Autopilot moves), services/notification_service.py
Calls:     models/notification.py
Tested in: tests/integration/test_autonomy.py

Row-level security limits every query to the signed-in user.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.notification import Notification


def add(db: Session, notification: Notification) -> Notification:
    db.add(notification)
    db.flush()
    db.refresh(notification)
    return notification


def latest(db: Session, limit: int = 30) -> list[Notification]:
    query = select(Notification).order_by(Notification.created_at.desc(), Notification.id).limit(limit)
    return list(db.scalars(query))


def unread_count(db: Session) -> int:
    return int(
        db.scalar(select(func.count()).select_from(Notification).where(Notification.read_at.is_(None))) or 0
    )


def mark_read(db: Session, at: datetime, notification_id: uuid.UUID | None = None) -> int:
    """One notification, or all unread ones when no id is given."""
    statement = update(Notification).where(Notification.read_at.is_(None)).values(read_at=at)
    if notification_id is not None:
        statement = statement.where(Notification.id == notification_id)
    return int(db.execute(statement).rowcount)  # type: ignore[attr-defined]
