"""
days_off.py — Which days the user means when they say they can't work: "I'm sick Tue–Wed",
"off Friday to Sunday", "clear tomorrow", "can't do anything till Thursday".

Called by: agents/replan_agent.py (intent replan, kind clear_today)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_days_off.py

Rules:
  1. A weekday name is its next date on or after today ("Tue" on a Wednesday is next Tuesday).
  2. "today", "tomorrow" and "day after tomorrow" are what they say.
  3. Two days joined by "-", "–", "to", "through", "and", "till" or "until" are a range, first to last;
     "till Friday" alone runs from today to Friday.
  4. A last day before the first wraps to the following week ("Sat to Mon").
  5. A range longer than MAX_DAYS, or text naming no day, gives None: the caller then clears only
     the rest of today, which is the old behaviour.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

MAX_DAYS = 14
_WEEKDAYS = {
    "mon": 0,
    "tue": 1,
    "tues": 1,
    "wed": 2,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}
_DAY = (
    r"(?:day after tomorrow|today|tomorrow|tmrw|"
    r"(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?\.?)"
)
_JOIN = r"\s*(?:-|–|—|to|through|thru|and|&|till|until)\s*"
_RANGE = re.compile(rf"\b(?P<first>{_DAY}){_JOIN}(?P<last>{_DAY})(?![a-z])", re.I)
_UNTIL = re.compile(rf"\b(?:till|until|through)\s+(?P<last>{_DAY})(?![a-z])", re.I)
_ONE = re.compile(rf"\b(?P<day>{_DAY})(?![a-z])", re.I)


def days_off(text: str, today: date) -> tuple[date, date] | None:
    """The first and last day the user can't work, both included; None when no day is named."""
    said = text or ""
    found = _RANGE.search(said)
    if found:
        first = _date_of(found["first"], today)
        last = _date_of(found["last"], today)
        if first is None or last is None:
            return None
        while last < first:  # rule 4
            last += timedelta(days=7)
        return _checked(first, last)
    until = _UNTIL.search(said)
    if until:
        last = _date_of(until["last"], today)
        return _checked(today, last) if last else None
    one = _ONE.search(said)
    if one:
        day = _date_of(one["day"], today)
        return (day, day) if day else None
    return None


def _date_of(word: str, today: date) -> date | None:
    w = word.lower().rstrip(".")
    if w == "today":
        return today
    if w in ("tomorrow", "tmrw"):
        return today + timedelta(days=1)
    if w == "day after tomorrow":
        return today + timedelta(days=2)
    for key in sorted(_WEEKDAYS, key=len, reverse=True):
        if w.startswith(key):
            return today + timedelta(days=(_WEEKDAYS[key] - today.weekday()) % 7)
    return None


def _checked(first: date, last: date | None) -> tuple[date, date] | None:
    if last is None or (last - first).days + 1 > MAX_DAYS:
        return None
    return (first, last)
