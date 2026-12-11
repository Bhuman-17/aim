"""
busy_time.py — Checks a busy time the user told the chat about ("office offsite tomorrow 9 to 7") before
it goes into their calendar: a real date that isn't past, times as the user said them, end after start.

Called by: services/chat_service.py (ChatReplanner.add_busy)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_busy_time.py

The model only copies the user's own words into a date and HH:MM times (agents/busy_agent.py); this file
decides whether they make a valid block. "All day" with no times is the whole day (00:00 to 23:59).
"""

from __future__ import annotations

import re
from datetime import date, time

_HHMM = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
ALL_DAY = (time(0, 0), time(23, 59))


class BusyTimeError(ValueError):
    """A busy time that can't go into the calendar; the message is shown to the user."""


def parse_hhmm(value: str | None) -> time | None:
    if not value:
        return None
    match = _HHMM.match(value.strip())
    if not match:
        raise BusyTimeError(f"I couldn't read the time “{value}”. Try something like “9 am to 7 pm”.")
    return time(int(match.group(1)), int(match.group(2)))


def check(
    day_iso: str, start: str | None, end: str | None, all_day: bool, today: date
) -> tuple[date, time, time]:
    """(day, start, end) for the calendar, or BusyTimeError with a friendly reason."""
    try:
        day = date.fromisoformat(day_iso)
    except (TypeError, ValueError) as error:
        raise BusyTimeError("Which day is that? Try “tomorrow 9 am to 7 pm”.") from error
    if day < today:
        raise BusyTimeError("That day has already passed, so there's nothing to move.")
    begin, finish = parse_hhmm(start), parse_hhmm(end)
    if begin is None and finish is None:
        if not all_day:
            raise BusyTimeError("What time are you busy? Try “tomorrow 9 am to 7 pm”, or say “all day”.")
        return day, *ALL_DAY
    if begin is None or finish is None:
        raise BusyTimeError("When does it start and end? Try “9 am to 7 pm”.")
    if finish <= begin:
        raise BusyTimeError("The end time must be after the start time.")
    return day, begin, finish
