"""
roles.py — What a signed-in person's roles allow (Operations: Admin + SLOs, Reviewer).

Called by: services/me_service.py (flags for the app), services/admin_service.py (the checks)
Calls:     core/config.py (ADMIN_ROLES, REVIEWER_ROLES)
Tested in: tests/unit/core/test_roles.py

Roles come ONLY from the verified sign-in token (<AUTH0_ROLE_NAMESPACE>/roles, core/security.py) or,
in local development, from LOCAL_USER_ROLES. They are never read from the database or the request
body, so a user can't give themselves a role. An admin may also see the Reviewer view.
"""

from __future__ import annotations

from app.core.config import get_settings
from app.core.errors import ForbiddenError
from app.core.user_context import UserContext


def is_admin(ctx: UserContext) -> bool:
    return bool(ctx.roles & set(get_settings().admin_roles))


def is_reviewer(ctx: UserContext) -> bool:
    return is_admin(ctx) or bool(ctx.roles & set(get_settings().reviewer_roles))


def require_admin(ctx: UserContext) -> None:
    if not is_admin(ctx):
        raise ForbiddenError("Only AIm admins can see this.")


def require_reviewer(ctx: UserContext) -> None:
    if not is_reviewer(ctx):
        raise ForbiddenError("Only AIm reviewers can see this.")
