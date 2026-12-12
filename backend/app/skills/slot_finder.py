"""
slot_finder.py — Finds the free time between busy blocks, day by day.

Called by: skills/scheduler.py, services/calendar_service.py
Calls:     skills/time_block.py
Tested in: tests/unit/skills/test_slot_finder.py

Fixes from the old calendar_service.py:
  * it never returns time that has already passed today (`now` is respected);
  * it gets all busy blocks in one list instead of opening a database connection per day;
  * the working day (e.g. 06:30 to 23:00) comes from the user's preferences, not hard-coded;
  * nothing starts sooner than LEAD_MINUTES from now, and every slot starts and ends on a quarter hour
    (QUARTER), so a plan never says "starts in 3 minutes" or "10:20-10:43" (production 12 Dec).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from app.skills.time_block import TimeBlock, merge_blocks

LEAD_MINUTES = 30  # the earliest a new session can start: now + 30 minutes
QUARTER = 15  # session times are rounded to the quarter hour


def round_up(moment: datetime, minutes: int = QUARTER) -> datetime:
    """The next quarter hour at or after `moment` (seconds dropped)."""
    base = moment.replace(second=0, microsecond=0)
    extra = (-base.minute) % minutes
    if extra == 0 and moment > base:
        extra = minutes
    return base + timedelta(minutes=extra)


def round_down(moment: datetime, minutes: int = QUARTER) -> datetime:
    base = moment.replace(second=0, microsecond=0)
    return base - timedelta(minutes=base.minute % minutes)


def earliest_start(now: datetime) -> datetime:
    """The first moment a new session may start: 30 minutes from now, on a quarter hour."""
    return round_up(now + timedelta(minutes=LEAD_MINUTES))


@dataclass(frozen=True)
class DayWindow:
    """The part of each day the user is willing to work, and which weekdays (0 = Monday)."""

    day_start: time = time(6, 30)
    day_end: time = time(23, 0)
    weekdays: frozenset[int] = field(default_factory=lambda: frozenset(range(7)))


def _days_between(first: date, last: date) -> list[date]:
    return [first + timedelta(days=offset) for offset in range((last - first).days + 1)]


def find_free_slots(
    busy: list[TimeBlock],
    window_start: datetime,
    window_end: datetime,
    day_window: DayWindow,
    now: datetime,
    min_minutes: int = 30,
) -> list[TimeBlock]:
    """
    Return free blocks of at least `min_minutes` between window_start and window_end,
    inside the user's working hours, skipping busy time and anything before `now` + 30 minutes,
    with starts and ends on quarter hours.
    """
    earliest = max(window_start, earliest_start(now))
    if earliest >= window_end:
        return []

    merged_busy = merge_blocks(busy)
    free: list[TimeBlock] = []

    for day in _days_between(earliest.date(), window_end.date()):
        if day.weekday() not in day_window.weekdays:
            continue

        day_open = max(datetime.combine(day, day_window.day_start, earliest.tzinfo), earliest)
        day_close = min(datetime.combine(day, day_window.day_end, earliest.tzinfo), window_end)
        cursor = day_open

        for block in merged_busy:
            if block.end <= cursor or block.start >= day_close:
                continue
            if block.start > cursor:
                _add_if_long_enough(free, cursor, block.start, min_minutes)
            cursor = max(cursor, block.end)
            if cursor >= day_close:
                break

        _add_if_long_enough(free, cursor, day_close, min_minutes)

    return free


def _add_if_long_enough(free: list[TimeBlock], start: datetime, end: datetime, min_minutes: int) -> None:
    start, end = round_up(start), round_down(end)
    if end > start and (end - start) >= timedelta(minutes=min_minutes):
        free.append(TimeBlock(start, end))


def total_free_minutes(slots: list[TimeBlock]) -> int:
    """Sum of all free minutes, used for the 'does this plan fit?' check."""
    return sum(slot.minutes for slot in slots)
