"""
days_off.py — Which days the user means when they say they can't work: "I'm sick Tue–Wed",
"off Friday to Sunday", "clear tomorrow", "away for the next 3 days", "sick this week".

Called by: agents/replan_agent.py (intent replan, kind clear_today)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_days_off.py

Rules:
  1. A weekday name is its next date on or after today ("Tue" on a Wednesday is next Tuesday).
  2. "today", "tomorrow" and "day after tomorrow" are what they say.
  3. Two days joined by "-", "–", "to", "through", "and", "till" or "until" are a range, first to last;
     "till Friday" alone runs from today to Friday. A list ("Tue, Wed and Thu") runs first to last.
  4. A last day before the first wraps to the following week ("Sat to Mon").
  5. "next 3 days" / "for two days" start today; "this week" runs to Sunday; "next week" is Mon to Sun.
  6. A day about something else is not a day off: "since Monday", "move everything to Sunday",
     "I have a test on Monday". "sat" and "sun" alone need a word like "on" before them ("I sat all day").
  7. A range longer than MAX_DAYS, or text naming no day off, gives None: the caller then clears only
     the rest of today.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

MAX_DAYS = 14
_WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_DAY = (
    r"(?:day after tomorrow|today|tomorrow|tmrw|monday|mon|tuesday|tues|tue|wednesday|wed|"
    r"thursday|thurs|thur|thu|friday|fri|saturday|sat|sunday|sun)\b"
)
_JOIN = r"\s*(?:-|–|—|,\s*and\b|,|\bto\b|\bthrough\b|\bthru\b|\band\b|&|\btill\b|\buntil\b)\s*"
_RANGE = re.compile(rf"\b(?P<first>{_DAY})(?:{_JOIN}{_DAY})*{_JOIN}(?P<last>{_DAY})", re.I)
_UNTIL = re.compile(rf"\b(?:till|until|through)\s+(?P<last>{_DAY})", re.I)
_ONE = re.compile(rf"\b(?P<day>{_DAY})", re.I)
_LENGTH = re.compile(r"\b(?P<lead>next|for)\s+(?P<n>\d{1,2}|two|three|four|five|six|seven)\s+days?\b", re.I)
_BEEN = re.compile(r"\b(?:been|was|were)\b", re.I)
_WEEK = re.compile(r"\b(?P<which>this|next|rest of the|rest of this)\s+week\b", re.I)
# rule 6: days that are not days off, taken out before reading the rest
_NOT_OFF = re.compile(
    rf"\bsince\s+(?:last\s+)?{_DAY}"
    rf"|\b(?:move|shift|push|postpone|reschedule)\b[^,.;]*?\b(?:to|on)\s+{_DAY}"
    r"|\b(?:have|has|got|there's|there is)\b[^,.;]{0,20}\b(?:exam|test|paper|interview|meeting|flight|class|"
    rf"deadline|appointment|match)\b[^,.;]{{0,12}}?{_DAY}"
    r"|(?<!\bon )(?<!\bthis )(?<!\bnext )(?<!\boff )(?<!\bsick )(?<!\bclear )(?<!\baway )"
    r"(?<!\btill )(?<!\buntil )(?<!\bto )(?<!\band )(?<![-–—&,] )(?<![-–—&,])\b(?:sat|sun)\b"
    rf"(?!{_JOIN}{_DAY})",
    re.I,
)


def days_off(text: str, today: date) -> tuple[date, date] | None:
    """The first and last day the user can't work, both included; None when no day is named."""
    said = _NOT_OFF.sub(" ", text or "")
    found = _RANGE.search(said)
    if found:
        first, last = _date_of(found["first"], today), _date_of(found["last"], today)
        return _checked(first, last if last >= first else last + timedelta(days=7))  # rule 4
    until = _UNTIL.search(said)
    if until:
        return _checked(today, _date_of(until["last"], today))
    length = _LENGTH.search(said)
    if length and (length["lead"].lower() == "next" or not _BEEN.search(said)):
        n = _NUMBERS.get(length["n"].lower()) or int(length["n"])
        return _checked(today, today + timedelta(days=n - 1)) if n else None
    one = _ONE.search(said)
    if one:
        day = _date_of(one["day"], today)
        return (day, day)
    week = _WEEK.search(said)
    if week:
        sunday = today + timedelta(days=6 - today.weekday())
        if week["which"].lower() == "next":
            return (sunday + timedelta(days=1), sunday + timedelta(days=7))
        return (today, sunday)
    return None


def _date_of(word: str, today: date) -> date:
    w = word.lower()
    if w == "today":
        return today
    if w in ("tomorrow", "tmrw"):
        return today + timedelta(days=1)
    if w == "day after tomorrow":
        return today + timedelta(days=2)
    return today + timedelta(days=(_WEEKDAYS[w[:3]] - today.weekday()) % 7)


def _checked(first: date, last: date) -> tuple[date, date] | None:
    return (first, last) if (last - first).days + 1 <= MAX_DAYS else None
