"""
plan_change_repository.py — All SQL about plan changes (re-plan proposals, approvals and undo).

Called by: services/replan_service.py
Calls:     SQLAlchemy, models/plan_change.py
Tested in: tests/integration/test_row_level_security.py (visibility), services tests (behaviour)

Row-level security: a change is visible through its goal, or to the user who asked for it.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.plan_change import PlanChange


def add_change(db: Session, change: PlanChange) -> PlanChange:
    db.add(change)
    db.flush()
    db.refresh(change)
    return change


def get_change(db: Session, change_id: uuid.UUID) -> PlanChange | None:
    return db.get(PlanChange, change_id)
