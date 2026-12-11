"""
user_repository.py — All SQL about users, spaces, memberships and preferences.

Called by: services/me_service.py (incl. delete_my_account, migration 0008), services/goal_service.py,
           services/calendar_service.py
Calls:     SQLAlchemy, models/
Tested in: tests/integration/test_repositories.py

Note there is no "WHERE user_id = ..." on most queries: row-level security already limits
every query to what the current user may see. Filters here are for meaning, not security.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.preference import Preference
from app.models.space import Membership, Space, SpaceKind
from app.models.user import User


def get_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def list_spaces(db: Session) -> list[Space]:
    return list(db.scalars(select(Space).order_by(Space.kind.desc(), Space.name)))


def get_personal_space(db: Session, user_id: uuid.UUID) -> Space | None:
    return db.scalar(select(Space).where(Space.kind == SpaceKind.PERSONAL, Space.owner_id == user_id))


def get_role(db: Session, space_id: uuid.UUID, user_id: uuid.UUID) -> str | None:
    return db.scalar(
        select(Membership.role).where(Membership.space_id == space_id, Membership.user_id == user_id)
    )


def get_preferences(db: Session, user_id: uuid.UUID) -> Preference | None:
    return db.get(Preference, user_id)


def update_preferences(db: Session, preference: Preference, changes: dict[str, object]) -> Preference:
    for field, value in changes.items():
        setattr(preference, field, value)
    db.flush()
    return preference


def set_display_name(db: Session, user: User, name: str) -> User:
    user.display_name = name
    db.flush()
    return user


def set_terms_accepted(db: Session, user: User, accepted_at: datetime) -> User:
    user.terms_accepted_at = accepted_at
    db.flush()
    return user


def delete_my_account(db: Session) -> dict[str, int]:
    """Migration 0008: deletes the CURRENT user (app.user_id) and only their own data; teams they own
    are deleted like "Delete team", teams they are in are left like "Leave team"."""
    result = db.execute(text("SELECT app_delete_my_account()")).scalar_one()
    return {"teams_deleted": int(result["teams_deleted"]), "teams_left": int(result["teams_left"])}
