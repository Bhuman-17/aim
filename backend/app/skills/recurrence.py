"""
recurrence.py — Expands repeating events ("college 9 to 4 every weekday") into real blocks.

Called by: services/calendar_service.py (when it collects busy time for a date range)
Calls:     python-dateutil's rrule (the standard RFC 5545 rules, same as Google Calendar)
Tested in: tests/unit/skills/test_recurrence.py

Why: the old code wrote ~2,500 copies of sleep/job/meal events into the database on every
home page visit. Now a routine is stored ONCE with a rule like "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"
and only expanded for the dates we are looking at.

One occurrence can be deleted or moved on its own: its start goes into `skipped` (like EXDATE).
`move_series` works out the new first occurrence when the user moves ALL of them.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from dateutil.rrule import rrulestr

from app.skills.time_block import TimeBlock

MAX_OCCURRENCES = 1000  # safety limit for very long ranges


def expand_occurrences(
    first: TimeBlock,
    rule: str | None,
    range_start: datetime,
    range_end: datetime,
    skipped: Iterable[datetime] = (),
) -> list[TimeBlock]:
    """Every occurrence of the event that overlaps [range_start, range_end), minus the skipped ones."""
    window = TimeBlock(range_start, range_end)
    if not rule:
        return [first] if first.overlaps(window) else []
    skip = set(skipped)

    length = first.end - first.start
    occurrences: list[TimeBlock] = []
    # Start looking one event-length early so an occurrence already running at range_start is included.
    for start in rrulestr(rule, dtstart=first.start).between(range_start - length, range_end, inc=True):
        block = TimeBlock(start, start + length)
        if block.overlaps(window) and start not in skip:
            occurrences.append(block)
        if len(occurrences) >= MAX_OCCURRENCES:
            break
    return occurrences


def is_occurrence(first: TimeBlock, rule: str | None, start: datetime) -> bool:
    """True when `start` is the start of one of the event's occurrences."""
    if not rule:
        return start == first.start
    return start in rrulestr(rule, dtstart=first.start).between(start, start, inc=True)


def move_series(first: TimeBlock, occurrence: datetime, new: TimeBlock) -> TimeBlock:
    """Move ALL occurrences: the dragged one went from `occurrence` to `new`.

    Only the time of day and the length change; the days stay as the rule says (a weekday routine
    stays on weekdays). Raises ValueError when the drag also changed the day.
    """
    if new.start.date() != occurrence.date():
        raise ValueError("A repeating event can only move to another time on the same day.")
    shifted = first.start + (new.start - occurrence)
    return TimeBlock(shifted, shifted + (new.end - new.start))
