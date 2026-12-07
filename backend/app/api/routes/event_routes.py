"""
event_routes.py — HTTP endpoints for calendar events (including quick events). No business logic here.

Called by: the frontend (src/api/eventsApi.ts)
Calls:     services/calendar_service.py
Tested in: tests/integration/test_event_routes.py

  POST    /api/v1/events              add an event; the reply lists sessions it clashes with
  PATCH   /api/v1/events/{event_id}   move / resize / rename (drag on the calendar); for a repeating
                                      event send occurrence_start + scope ("this" or "all")
  DELETE  /api/v1/events/{event_id}   ?occurrence_start=...&scope=this deletes one occurrence
"""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.event_schemas import EventCreate, EventCreatedOut, EventUpdate
from app.services import calendar_service

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=EventCreatedOut, status_code=status.HTTP_201_CREATED)
def add_event(data: EventCreate, ctx: UserContext = Depends(get_user_context)) -> EventCreatedOut:
    return calendar_service.add_event(ctx, data)


@router.patch("/{event_id}", response_model=EventCreatedOut)
def update_event(
    event_id: uuid.UUID, changes: EventUpdate, ctx: UserContext = Depends(get_user_context)
) -> EventCreatedOut:
    return calendar_service.update_event(ctx, event_id, changes)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: uuid.UUID,
    occurrence_start: datetime | None = Query(default=None),
    scope: Literal["this", "all"] = Query(default="all"),
    ctx: UserContext = Depends(get_user_context),
) -> Response:
    calendar_service.delete_event(ctx, event_id, occurrence_start, scope)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
