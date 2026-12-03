"""
me_service.py — The signed-in user's profile, spaces and preferences.

Called by: api/routes/me_routes.py
Calls:     repositories/user_repository.py
Tested in: tests/integration/test_me_routes.py
"""

from __future__ import annotations

from app.core.errors import NotFoundError
from app.core.user_context import UserContext
from app.repositories import user_repository
from app.schemas.me_schemas import MeOut, PreferencesOut, PreferencesUpdate, SpaceOut


def get_me(ctx: UserContext) -> MeOut:
    user = user_repository.get_user(ctx.db, ctx.user_id)
    preferences = user_repository.get_preferences(ctx.db, ctx.user_id)
    if user is None or preferences is None:
        raise NotFoundError("User")
    return MeOut(
        id=user.id,
        display_name=user.display_name,
        email=user.email,
        timezone=user.timezone,
        terms_accepted_at=user.terms_accepted_at,
        spaces=[SpaceOut.model_validate(space) for space in user_repository.list_spaces(ctx.db)],
        preferences=PreferencesOut.model_validate(preferences),
    )


def update_preferences(ctx: UserContext, changes: PreferencesUpdate) -> PreferencesOut:
    preferences = user_repository.get_preferences(ctx.db, ctx.user_id)
    if preferences is None:
        raise NotFoundError("Preferences")
    updated = user_repository.update_preferences(ctx.db, preferences, changes.model_dump(exclude_none=True))
    return PreferencesOut.model_validate(updated)


def accept_terms(ctx: UserContext) -> MeOut:
    """Record that the user accepted the consent screen (docs/DISCLAIMERS.md, section 1). Idempotent."""
    user = user_repository.get_user(ctx.db, ctx.user_id)
    if user is None:
        raise NotFoundError("User")
    if user.terms_accepted_at is None:
        user_repository.set_terms_accepted(ctx.db, user, ctx.now())
    return get_me(ctx)
