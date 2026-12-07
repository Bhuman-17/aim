"""
me_routes.py — HTTP endpoints for the signed-in user. No business logic here.

Called by: the frontend (src/api/meApi.ts)
Calls:     services/me_service.py
Tested in: tests/integration/test_me_routes.py

  GET  /api/v1/me               who am I, my spaces, my preferences
  PUT  /api/v1/me/preferences   change working hours, focus level, approval mode...
  POST /api/v1/me/accept-terms  the consent screen
  POST /api/v1/me/delete-account  {"confirm": "DELETE"}: deletes me and only my data (migration 0008)
"""

from fastapi import APIRouter, Depends

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.me_schemas import (
    AccountDeletedOut,
    AccountDeleteIn,
    MeOut,
    PreferencesOut,
    PreferencesUpdate,
)
from app.services import me_service

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=MeOut)
def read_me(ctx: UserContext = Depends(get_user_context)) -> MeOut:
    return me_service.get_me(ctx)


@router.put("/preferences", response_model=PreferencesOut)
def change_preferences(
    changes: PreferencesUpdate, ctx: UserContext = Depends(get_user_context)
) -> PreferencesOut:
    return me_service.update_preferences(ctx, changes)


@router.post("/accept-terms", response_model=MeOut)
def accept_terms(ctx: UserContext = Depends(get_user_context)) -> MeOut:
    return me_service.accept_terms(ctx)


@router.post("/delete-account", response_model=AccountDeletedOut)
def delete_account(data: AccountDeleteIn, ctx: UserContext = Depends(get_user_context)) -> AccountDeletedOut:
    return me_service.delete_account(ctx, data)
