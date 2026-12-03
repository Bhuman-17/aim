"""
recurrence.py — Expands repeating events ("college 9 to 4 every weekday") into real blocks.

Called by: services/calendar_service.py (when it collects busy time for a date range)
Calls:     python-dateutil's rrule (the standard RFC 5545 rules, same as Google Calendar)
Tested in: tests/unit/skills/test_recurrence.py

Why: the old code wrote ~2,500 copies of sleep/job/meal events into the database on every
home page visit. Now a routine is stored ONCE with a rule like "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"
and only expanded for the dates we are looking at.
"""

from __future__ import annotations

from datetime import datetime

from dateutil.rrule import rrulestr

from app.skills.time_block import TimeBlock

MAX_OCCURRENCES = 1000  # safety limit for very long ranges


def expand_occurrences(
    first: TimeBlock,
    rule: str | None,
    range_start: datetime,
    range_end: datetime,
) -> list[TimeBlock]:
    """Every occurrence of the event that overlaps [range_start, range_end)."""
    window = TimeBlock(range_start, range_end)
    if not rule:
        return [first] if first.overlaps(window) else []

    length = first.end - first.start
    occurrences: list[TimeBlock] = []
    # Start looking one event-length early so an occurrence already running at range_start is included.
    for start in rrulestr(rule, dtstart=first.start).between(range_start - length, range_end, inc=True):
        block = TimeBlock(start, start + length)
        if block.overlaps(window):
            occurrences.append(block)
        if len(occurrences) >= MAX_OCCURRENCES:
            break
    return occurrences
