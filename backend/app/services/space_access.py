"""
space_access.py — Decides which space an action happens in, and whether the user may write there.

Called by: services/goal_service.py, services/calendar_service.py
Calls:     repositories/user_repository.py
Tested in: tests/unit/services/test_space_access.py

Row-level security already stops anyone touching a space they are not in. This adds the
team rules on top: a "viewer" (e.g. a mentor) can read a team space but not change it, and
`space_role` tells the services who manages a team (owner / lead) for per-item rules
(only the event's owner may change it; only the goal's creator or a manager may archive it).
"""

from __future__ import annotations

import uuid

from app.core.errors import ForbiddenError, NotFoundError
from app.core.user_context import UserContext
from app.models.space import MemberRole
from app.repositories import user_repository

WRITE_ROLES = {MemberRole.OWNER, MemberRole.LEAD, MemberRole.MEMBER}
MANAGE_ROLES = {MemberRole.OWNER, MemberRole.LEAD}


def resolve_writable_space(ctx: UserContext, space_id: uuid.UUID | None) -> uuid.UUID:
    """Return the space to write into (personal space if none given), or raise."""
    if space_id is None:
        personal = user_repository.get_personal_space(ctx.db, ctx.user_id)
        if personal is None:
            raise NotFoundError("Personal space")
        return personal.id

    role = user_repository.get_role(ctx.db, space_id, ctx.user_id)
    if role is None:
        raise NotFoundError("Space")  # same answer as "does not exist", so nothing leaks
    if role not in WRITE_ROLES:
        raise ForbiddenError("Viewers can't change this space.")
    return space_id


def space_role(ctx: UserContext, space_id: uuid.UUID) -> str | None:
    """The caller's role in a space (owner / lead / member / viewer), or None if not a member."""
    return user_repository.get_role(ctx.db, space_id, ctx.user_id)
