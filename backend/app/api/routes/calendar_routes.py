"""
calendar_routes.py — Read-only calendar views: everything in a range, and free time. No business logic here.

Called by: the frontend (src/api/calendarApi.ts) — FullCalendar asks for one visible range at a time
Calls:     services/calendar_service.py
Tested in: tests/integration/test_calendar_routes.py

  GET /api/v1/calendar?start=...&end=...             events (recurring ones expanded) + work sessions
  GET /api/v1/calendar/free-slots?start=...&end=...  free time inside the user's working hours
"""

from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime

from app.api.deps import get_user_context
from app.core.errors import ValidationFailedError
from app.core.user_context import UserContext
from app.schemas.event_schemas import CalendarItemOut, FreeSlotOut
from app.services import calendar_service

router = APIRouter(prefix="/calendar", tags=["calendar"])

MAX_RANGE = timedelta(days=62)  # FullCalendar's month view plus margins


def _check_range(start: AwareDatetime, end: AwareDatetime) -> None:
    if end <= start:
        raise ValidationFailedError("`end` must be after `start`.")
    if end - start > MAX_RANGE:
        raise ValidationFailedError("Ask for at most 62 days at a time.")


@router.get("", response_model=list[CalendarItemOut])
def read_calendar(
    start: AwareDatetime = Query(...),
    end: AwareDatetime = Query(...),
    ctx: UserContext = Depends(get_user_context),
) -> list[CalendarItemOut]:
    _check_range(start, end)
    return calendar_service.list_calendar(ctx, start, end)


@router.get("/free-slots", response_model=list[FreeSlotOut])
def read_free_slots(
    start: AwareDatetime = Query(...),
    end: AwareDatetime = Query(...),
    min_minutes: int = Query(30, ge=15, le=480),
    ctx: UserContext = Depends(get_user_context),
) -> list[FreeSlotOut]:
    _check_range(start, end)
    return calendar_service.free_slots(ctx, start, end, min_minutes)
