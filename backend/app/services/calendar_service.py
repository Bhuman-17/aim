"""
calendar_service.py — Business logic for the calendar: events, busy time, free time, clashes.

Called by: api/routes/event_routes.py, api/routes/calendar_routes.py,
           services/plan_service.py, services/replan_service.py
Calls:     repositories/event_repository.py, repositories/work_session_repository.py,
           repositories/user_repository.py, skills/recurrence.py, skills/slot_finder.py,
           skills/conflict_checker.py, services/replan_service.py (after an event clashes)
Tested in: tests/unit/services/test_calendar_service.py

This file decides WHAT happens; the skills do the time maths; the repositories do the SQL.
Adding or moving a one-off event reports the sessions it clashes with and asks replan_service for a
plan change (proposed, or applied straight away when approval_mode is "auto").
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import datetime, time, timedelta

from app.core.errors import ForbiddenError, NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.models.event import Event, EventKind, EventSource
from app.repositories import event_repository, user_repository, work_session_repository
from app.schemas.event_schemas import (
    CalendarItemOut,
    ClashOut,
    EventCreate,
    EventCreatedOut,
    EventOut,
    EventUpdate,
    FreeSlotOut,
)
from app.services import replan_service
from app.services.space_access import resolve_writable_space
from app.skills.conflict_checker import PlannedSession, find_conflicts
from app.skills.recurrence import expand_occurrences, is_occurrence, move_series
from app.skills.slot_finder import DayWindow, find_free_slots
from app.skills.time_block import TimeBlock

REPEATING_CHECK_DAYS = 366  # a new repeating event re-plans clashing sessions up to a year ahead


def _event_blocks(ctx: UserContext, event: Event, start: datetime, end: datetime) -> list[TimeBlock]:
    """All occurrences of one event in the range, in the user's time zone (so weekdays are right)."""
    first = TimeBlock(event.starts_at.astimezone(ctx.tz), event.ends_at.astimezone(ctx.tz))
    return expand_occurrences(
        first, event.recurrence, start.astimezone(ctx.tz), end.astimezone(ctx.tz), event.skipped_starts
    )


def list_calendar(ctx: UserContext, start: datetime, end: datetime) -> list[CalendarItemOut]:
    items: list[CalendarItemOut] = []
    for event in event_repository.list_events_touching(ctx.db, start, end):
        for block in _event_blocks(ctx, event, start, end):
            items.append(
                CalendarItemOut(
                    item_type="event",
                    id=event.id,
                    title=event.title,
                    starts_at=block.start,
                    ends_at=block.end,
                    kind=event.kind,
                    recurring=bool(event.recurrence),
                )
            )
    for session, step_title, goal_id in work_session_repository.list_sessions_with_titles(
        ctx.db, ctx.user_id, start, end
    ):
        items.append(
            CalendarItemOut(
                item_type="work_session",
                id=session.id,
                title=step_title,
                goal_id=goal_id,
                starts_at=session.starts_at,
                ends_at=session.ends_at,
                kind="flexible",
                status=session.status,
                is_pinned=session.is_pinned,
            )
        )
    return sorted(items, key=lambda item: item.starts_at)


def busy_blocks(
    ctx: UserContext, start: datetime, end: datetime, exclude_session_ids: set[uuid.UUID] | None = None
) -> list[TimeBlock]:
    """Everything that occupies time: event occurrences plus planned work sessions (minus excluded ones)."""
    blocks: list[TimeBlock] = []
    for event in event_repository.list_events_touching(ctx.db, start, end):
        blocks.extend(_event_blocks(ctx, event, start, end))
    for session in work_session_repository.list_planned_sessions(ctx.db, ctx.user_id, start, end):
        if exclude_session_ids and session.id in exclude_session_ids:
            continue
        blocks.append(TimeBlock(session.starts_at.astimezone(ctx.tz), session.ends_at.astimezone(ctx.tz)))
    return blocks


def day_window_for_user(ctx: UserContext) -> DayWindow:
    preferences = user_repository.get_preferences(ctx.db, ctx.user_id)
    if preferences is None:
        return DayWindow()
    return DayWindow(
        day_start=preferences.day_start,
        day_end=preferences.day_end,
        weekdays=frozenset(preferences.work_weekdays),
    )


def free_blocks(
    ctx: UserContext,
    start: datetime,
    end: datetime,
    min_minutes: int = 30,
    exclude_session_ids: set[uuid.UUID] | None = None,
    opens_at: time | None = None,
) -> list[TimeBlock]:
    """Free time inside the user's working hours, in their time zone (used by plan/replan services too).
    `opens_at`: a time the user asked for in this plan ("gym at 6 am") opens the day that early."""
    day_window = day_window_for_user(ctx)
    if opens_at is not None and opens_at < day_window.day_start:
        day_window = replace(day_window, day_start=opens_at)
    return find_free_slots(
        busy=busy_blocks(ctx, start, end, exclude_session_ids),
        window_start=start.astimezone(ctx.tz),
        window_end=end.astimezone(ctx.tz),
        day_window=day_window,
        now=ctx.now(),
        min_minutes=min_minutes,
    )


def free_slots(ctx: UserContext, start: datetime, end: datetime, min_minutes: int = 30) -> list[FreeSlotOut]:
    slots = free_blocks(ctx, start, end, min_minutes)
    return [FreeSlotOut(starts_at=s.start, ends_at=s.end, minutes=s.minutes) for s in slots]


def add_event(
    ctx: UserContext, data: EventCreate, source: EventSource = EventSource.MANUAL
) -> EventCreatedOut:
    space_id = resolve_writable_space(ctx, data.space_id)
    event = event_repository.add_event(
        ctx.db,
        Event(
            space_id=space_id,
            owner_id=ctx.user_id,
            title=data.title.strip(),
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            kind=data.kind,
            recurrence=data.recurrence,
            source=source,
        ),
    )
    return _created(ctx, event)


def update_event(ctx: UserContext, event_id: uuid.UUID, changes: EventUpdate) -> EventCreatedOut:
    event = _writable_event(ctx, event_id)
    fields = changes.model_dump(exclude_unset=True, exclude={"occurrence_start", "scope"})
    if event.recurrence and ("starts_at" in fields or "ends_at" in fields):
        return _move_occurrences(ctx, event, changes)
    for field, value in fields.items():
        setattr(event, field, value)
    if event.ends_at <= event.starts_at:
        raise ValidationFailedError("The event must end after it starts.")
    ctx.db.flush()
    return _created(ctx, event)


def delete_event(
    ctx: UserContext, event_id: uuid.UUID, occurrence_start: datetime | None = None, scope: str = "all"
) -> None:
    """Delete an event; for a repeating one, `scope="this"` deletes only the occurrence given."""
    event = _writable_event(ctx, event_id)
    if event.recurrence and scope == "this":
        event.skipped_starts = [*event.skipped_starts, _occurrence(ctx, event, occurrence_start)]
        ctx.db.flush()
        return
    event_repository.delete_event(ctx.db, event)


def _writable_event(ctx: UserContext, event_id: uuid.UUID) -> Event:
    event = event_repository.get_event(ctx.db, event_id)
    if event is None:
        raise NotFoundError("Event")
    resolve_writable_space(ctx, event.space_id)
    # In a team space every member can SEE an event, but only the person who added it changes it.
    # (Row-level security would let a teammate delete it, and fail an update with a raw DB error.)
    if event.owner_id != ctx.user_id:
        raise ForbiddenError("Only the person who added this event can change or delete it.")
    return event


def _occurrence(ctx: UserContext, event: Event, start: datetime | None) -> datetime:
    first = TimeBlock(event.starts_at.astimezone(ctx.tz), event.ends_at.astimezone(ctx.tz))
    if start is None or not is_occurrence(first, event.recurrence, start.astimezone(ctx.tz)):
        raise ValidationFailedError("Pick which time of this repeating event you mean.")
    return start


def _move_occurrences(ctx: UserContext, event: Event, changes: EventUpdate) -> EventCreatedOut:
    """A repeating event was dragged: move only that occurrence, or all of them."""
    occurrence = _occurrence(ctx, event, changes.occurrence_start)
    length = event.ends_at - event.starts_at
    new_start = changes.starts_at or (changes.ends_at - length if changes.ends_at else occurrence)
    new_end = changes.ends_at or new_start + length
    if new_end <= new_start:
        raise ValidationFailedError("The event must end after it starts.")
    if changes.scope == "this":
        # Skip this occurrence and put a one-off copy at the new time (clashes re-plan as usual).
        event.skipped_starts = [*event.skipped_starts, occurrence]
        ctx.db.flush()
        copy = EventCreate(
            title=event.title,
            starts_at=new_start,
            ends_at=new_end,
            kind=EventKind(event.kind),
            space_id=event.space_id,
        )
        return add_event(ctx, copy)
    first = TimeBlock(event.starts_at.astimezone(ctx.tz), event.ends_at.astimezone(ctx.tz))
    new = TimeBlock(new_start.astimezone(ctx.tz), new_end.astimezone(ctx.tz))
    try:
        moved = move_series(first, occurrence.astimezone(ctx.tz), new)
    except ValueError as error:
        raise ValidationFailedError(str(error)) from error
    event.starts_at, event.ends_at = moved.start, moved.end
    # Skipped occurrences keep their place in the series: shift them by the same amount.
    shift = moved.start - first.start
    event.skipped_starts = [s + shift for s in event.skipped_starts]
    ctx.db.flush()
    return _created(ctx, event)


def _created(ctx: UserContext, event: Event) -> EventCreatedOut:
    blocks = _blocks_to_check(ctx, event)
    clashes = _clashes_for(ctx, blocks)
    change = replan_service.replan_after_event(ctx, blocks, event.title) if clashes else None
    return EventCreatedOut(event=EventOut.model_validate(event), clashes=clashes, plan_change=change)


def _blocks_to_check(ctx: UserContext, event: Event) -> list[TimeBlock]:
    """The event itself, or - for a repeating event - every future occurrence within a year."""
    if not event.recurrence:
        return [TimeBlock(event.starts_at.astimezone(ctx.tz), event.ends_at.astimezone(ctx.tz))]
    now = ctx.now()
    return _event_blocks(ctx, event, now, now + timedelta(days=REPEATING_CHECK_DAYS))


def _clashes_for(ctx: UserContext, blocks: list[TimeBlock]) -> list[ClashOut]:
    """Which planned sessions these event blocks overlap (each session once)."""
    if not blocks:
        return []
    start, end = min(b.start for b in blocks), max(b.end for b in blocks)
    sessions = [
        PlannedSession(
            session_id=str(s.id),
            step_id=str(s.step_id),
            block=TimeBlock(s.starts_at.astimezone(ctx.tz), s.ends_at.astimezone(ctx.tz)),
            is_flexible=not s.is_pinned,
        )
        for s in work_session_repository.list_planned_sessions(ctx.db, ctx.user_id, start, end)
    ]
    clashes: dict[str, ClashOut] = {}
    for block in blocks:
        for c in find_conflicts(block, sessions, now=ctx.now()):
            clashes.setdefault(
                c.session.session_id,
                ClashOut(
                    session_id=c.session.session_id,
                    step_id=c.session.step_id,
                    starts_at=c.session.block.start,
                    ends_at=c.session.block.end,
                    action=c.action,
                    minutes_done=c.minutes_done,
                ),
            )
    return list(clashes.values())
