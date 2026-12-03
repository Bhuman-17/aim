"""
goal_repository.py — All SQL about goals (and later their steps and answers).

Called by: services/goal_service.py
Calls:     SQLAlchemy, models/goal.py
Tested in: tests/integration/test_repositories.py
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.goal import Goal, GoalStatus


def add_goal(db: Session, goal: Goal) -> Goal:
    db.add(goal)
    db.flush()  # sends the INSERT so the database fills in id and created_at
    db.refresh(goal)
    return goal


def get_goal(db: Session, goal_id: uuid.UUID) -> Goal | None:
    return db.get(Goal, goal_id)


def list_goals(db: Session, include_archived: bool = False) -> list[Goal]:
    query = select(Goal).order_by(Goal.deadline)
    if not include_archived:
        query = query.where(Goal.status != GoalStatus.ARCHIVED)
    return list(db.scalars(query))
