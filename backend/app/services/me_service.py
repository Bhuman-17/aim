"""
me_service.py — The signed-in user's profile, spaces and preferences, and deleting the account.

Called by: api/routes/me_routes.py
Calls:     repositories/user_repository.py, integrations/object_storage.py (deletes the user's kept
           PDFs after the account is deleted, when R2 is configured)
Tested in: tests/integration/test_me_routes.py, tests/integration/test_delete_account.py,
           tests/unit/services/test_me_service.py
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable

from sqlalchemy.exc import DBAPIError

from app.core import roles
from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.integrations.object_storage import ObjectStorage, StorageError, get_object_storage, user_prefix
from app.repositories import user_repository
from app.schemas.me_schemas import (
    AccountDeletedOut,
    AccountDeleteIn,
    MeOut,
    PreferencesOut,
    PreferencesUpdate,
    ProfileUpdate,
    SpaceOut,
)
from app.skills import life_areas
from app.skills.autonomy import Autonomy, approval_mode_for
from app.skills.display_name import clean_name

logger = logging.getLogger(__name__)


def get_me(ctx: UserContext) -> MeOut:
    user = user_repository.get_user(ctx.db, ctx.user_id)
    preferences = user_repository.get_preferences(ctx.db, ctx.user_id)
    if user is None or preferences is None:
        raise NotFoundError("User")
    name = clean_name(user.display_name)  # an email saved by an older sign-in is not a name
    return MeOut(
        id=user.id,
        display_name=name,
        needs_name=name is None,
        email=user.email,
        timezone=user.timezone,
        terms_accepted_at=user.terms_accepted_at,
        spaces=[SpaceOut.model_validate(space) for space in user_repository.list_spaces(ctx.db)],
        preferences=PreferencesOut.model_validate(preferences),
        roles=sorted(ctx.roles),
        is_admin=roles.is_admin(ctx),
        is_reviewer=roles.is_reviewer(ctx),
        voice_enabled=get_settings().elevenlabs_enabled,
        teams_enabled=get_settings().teams_enabled,
    )


def update_profile(ctx: UserContext, changes: ProfileUpdate) -> MeOut:
    """Save the name AIm calls the user (asked once on first sign-in, editable on the You page)."""
    name = clean_name(changes.display_name)
    if name is None:
        raise ValidationFailedError("Please enter a name, not an email address.")
    user = user_repository.get_user(ctx.db, ctx.user_id)
    if user is None:
        raise NotFoundError("User")
    user_repository.set_display_name(ctx.db, user, name)
    return get_me(ctx)


def update_preferences(ctx: UserContext, changes: PreferencesUpdate) -> PreferencesOut:
    preferences = user_repository.get_preferences(ctx.db, ctx.user_id)
    if preferences is None:
        raise NotFoundError("Preferences")
    values = changes.model_dump(exclude_none=True)
    for key in ("quiet_start", "quiet_end"):  # null is meaningful here: quiet hours off
        if key in changes.model_fields_set:
            values[key] = getattr(changes, key)
    if "autonomy" in values:  # keep the old setting in step for the previous app version
        values["approval_mode"] = approval_mode_for(values["autonomy"])
    elif "approval_mode" in values:
        values["autonomy"] = Autonomy.AUTOPILOT if values["approval_mode"] == "auto" else Autonomy.COPILOT
    if "area_names" in values:
        values["area_names"] = life_areas.clean_names(values["area_names"])
    updated = user_repository.update_preferences(ctx.db, preferences, values)
    return PreferencesOut.model_validate(updated)


def accept_terms(ctx: UserContext) -> MeOut:
    """Record that the user accepted the consent screen (docs/DISCLAIMERS.md, section 1). Idempotent."""
    user = user_repository.get_user(ctx.db, ctx.user_id)
    if user is None:
        raise NotFoundError("User")
    if user.terms_accepted_at is None:
        user_repository.set_terms_accepted(ctx.db, user, ctx.now())
    return get_me(ctx)


def delete_account(
    ctx: UserContext, data: AccountDeleteIn, storage: Callable[[], ObjectStorage | None] = get_object_storage
) -> AccountDeletedOut:
    """Deletes the signed-in user and only their own data (migration 0008's app_delete_my_account,
    which acts on the current user only). `data.confirm` was already checked by the schema."""
    del data  # its only job is to prove the user typed the confirmation
    try:
        with ctx.db.begin_nested():
            counts = user_repository.delete_my_account(ctx.db)
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) == "42501":
            raise ForbiddenError("You need to be signed in to delete your account.") from error
        raise
    ctx.db.expire_all()  # the function deleted rows behind the ORM's back
    _delete_files(storage(), ctx.user_id)
    return AccountDeletedOut(**counts)


def _delete_files(store: ObjectStorage | None, user_id: uuid.UUID) -> None:
    """Every kept PDF of this user (R2 folder users/<id>/). Best effort: the account is already gone,
    so a failure is logged for the operator (with the user id) and never shown as an error."""
    if store is None:
        return
    try:
        store.delete_prefix(user_prefix(user_id))
    except StorageError as error:
        logger.error(
            "Deleting the files of deleted user %s failed (%s); remove users/%s/ by hand",
            user_id,
            error,
            user_id,
        )
