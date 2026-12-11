"""
plan_change_repository.py — All SQL about plan changes (re-plan proposals, approvals and undo).

Called by: services/replan_service.py (also list_for_goal: the plan page's Changes tab)
Calls:     SQLAlchemy, models/plan_change.py
Tested in: tests/integration/test_row_level_security.py (visibility), services tests (behaviour)

Row-level security: a change is visible through its goal, or to the user who asked for it.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, text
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


GOAL_CHANGES_LIMIT = 30


def list_for_goal(db: Session, goal_id: uuid.UUID) -> list[PlanChange]:
    """Changes for this goal, or that moved one of its sessions, newest first (row-level security applies)."""
    ids = (
        db.execute(
            text(
                """
            SELECT pc.id FROM plan_changes pc
            WHERE pc.goal_id = :goal_id
               OR EXISTS (
                    SELECT 1 FROM jsonb_array_elements(pc.after) item
                    JOIN work_sessions ws ON ws.id::text = item->>'session_id'
                    JOIN steps s ON s.id = ws.step_id
                    WHERE s.goal_id = :goal_id)
            ORDER BY pc.created_at DESC
            LIMIT :limit
            """
            ),
            {"goal_id": goal_id, "limit": GOAL_CHANGES_LIMIT},
        )
        .scalars()
        .all()
    )
    if not ids:
        return []
    rows = db.scalars(select(PlanChange).where(PlanChange.id.in_(ids))).all()
    return sorted(rows, key=lambda c: c.created_at, reverse=True)
