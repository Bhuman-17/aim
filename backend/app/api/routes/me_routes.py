"""
me_routes.py — HTTP endpoints for the signed-in user. No business logic here.

Called by: the frontend (src/api/meApi.ts)
Calls:     services/me_service.py, services/export_service.py
Tested in: tests/integration/test_me_routes.py

  GET  /api/v1/me               who am I, my spaces, my preferences
  PUT  /api/v1/me/preferences   change working hours, focus level, approval mode...
  POST /api/v1/me/accept-terms  the consent screen
  GET  /api/v1/me/export        "Export my data": a ZIP of my goals, plans, calendar, memory, notes list
  POST /api/v1/me/delete-account  {"confirm": "DELETE"}: deletes me and only my data (migration 0008)
  GET  /api/v1/me/facts         what AIm remembers about me (the "You" page)
  POST /api/v1/me/facts         add a fact myself
  PATCH /api/v1/me/facts/{id}   change one; DELETE /api/v1/me/facts/{id} forgets it
  GET  /api/v1/me/notifications what AIm did on its own (Autopilot moves, with Undo)
  POST /api/v1/me/notifications/read  ?id=... one, or all when no id is given
"""

import uuid

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.me_schemas import (
    AccountDeletedOut,
    AccountDeleteIn,
    FactIn,
    FactOut,
    FactUpdate,
    MeOut,
    NotificationsOut,
    PreferencesOut,
    PreferencesUpdate,
    ProfileUpdate,
)
from app.services import export_service, me_service, memory_service, notification_service

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=MeOut)
def read_me(ctx: UserContext = Depends(get_user_context)) -> MeOut:
    return me_service.get_me(ctx)


@router.patch("", response_model=MeOut)
def update_me(data: ProfileUpdate, ctx: UserContext = Depends(get_user_context)) -> MeOut:
    return me_service.update_profile(ctx, data)


@router.put("/preferences", response_model=PreferencesOut)
def change_preferences(
    changes: PreferencesUpdate, ctx: UserContext = Depends(get_user_context)
) -> PreferencesOut:
    return me_service.update_preferences(ctx, changes)


@router.get("/export", response_class=Response)
def export_my_data(ctx: UserContext = Depends(get_user_context)) -> Response:
    name, body = export_service.export_zip(ctx)
    return Response(
        content=body,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )


@router.post("/accept-terms", response_model=MeOut)
def accept_terms(ctx: UserContext = Depends(get_user_context)) -> MeOut:
    return me_service.accept_terms(ctx)


@router.post("/delete-account", response_model=AccountDeletedOut)
def delete_account(data: AccountDeleteIn, ctx: UserContext = Depends(get_user_context)) -> AccountDeletedOut:
    return me_service.delete_account(ctx, data)


@router.get("/facts", response_model=list[FactOut])
def list_facts(ctx: UserContext = Depends(get_user_context)) -> list[FactOut]:
    return memory_service.list_facts(ctx)


@router.post("/facts", response_model=FactOut, status_code=201)
def add_fact(data: FactIn, ctx: UserContext = Depends(get_user_context)) -> FactOut:
    return memory_service.add_fact(ctx, data)


@router.patch("/facts/{fact_id}", response_model=FactOut)
def update_fact(
    fact_id: uuid.UUID, data: FactUpdate, ctx: UserContext = Depends(get_user_context)
) -> FactOut:
    return memory_service.update_fact(ctx, fact_id, data)


@router.delete("/facts/{fact_id}", status_code=204)
def delete_fact(fact_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> Response:
    memory_service.delete_fact(ctx, fact_id)
    return Response(status_code=204)


@router.get("/notifications", response_model=NotificationsOut)
def list_notifications(ctx: UserContext = Depends(get_user_context)) -> NotificationsOut:
    return notification_service.list_notifications(ctx)


@router.post("/notifications/read", response_model=NotificationsOut)
def mark_notifications_read(
    id: uuid.UUID | None = None, ctx: UserContext = Depends(get_user_context)
) -> NotificationsOut:
    return notification_service.mark_read(ctx, id)
