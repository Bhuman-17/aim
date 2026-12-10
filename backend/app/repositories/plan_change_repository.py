"""
plan_change_repository.py — All SQL about plan changes (re-plan proposals, approvals and undo).

Called by: services/replan_service.py
Calls:     SQLAlchemy, models/plan_change.py
Tested in: tests/integration/test_row_level_security.py (visibility), services tests (behaviour)

Row-level security: a change is visible through its goal, or to the user who asked for it.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.plan_change import PlanChange, PlanChangeStatus


def add_change(db: Session, change: PlanChange) -> PlanChange:
    db.add(change)
    db.flush()
    db.refresh(change)
    return change


def get_change(db: Session, change_id: uuid.UUID) -> PlanChange | None:
    return db.get(PlanChange, change_id)


def rebooked_session_ids(db: Session, user_id: uuid.UUID, since: datetime) -> set[str]:
    """Sessions a proposed or applied change (made since `since`) already finds new time for."""
    query = select(PlanChange.after).where(
        PlanChange.requested_by == user_id,
        PlanChange.created_at >= since,
        PlanChange.status.in_([PlanChangeStatus.PROPOSED, PlanChangeStatus.APPLIED]),
    )
    return {str(item.get("session_id")) for after in db.scalars(query) for item in after or []}
