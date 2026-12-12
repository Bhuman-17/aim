"""
days_off.py — Which days the user means when they say they can't work: "I'm sick Tue–Wed",
"off 15-17 Dec", "clear tomorrow", "away for the next 3 days", "kal aur parso", "back on Monday".

Called by: agents/replan_agent.py (intent replan, kind clear_today)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_days_off.py

Rules:
  1. A weekday name is its next date on or after today ("Tue" on a Wednesday is next Tuesday).
  2. "today"/"aaj", "tomorrow"/"kal" and "day after tomorrow"/"parso" are what they say.
  3. Two days joined by "-", "–", "to", "through", "till" or "until" are a range, first to last;
     "till Friday" alone runs from today to Friday.
  4. A last day before the first wraps to the following week ("Sat to Mon").
  5. "next 3 days" / "for two days" start today, or on the day named ("from Friday for 3 days");
     "this week" runs to Sunday, "next week" is Mon to Sun, "this weekend" is Sat and Sun.
  6. "15-17 Dec", "from the 15th to the 17th", "20 December": the next such dates.
  7. "back on Monday" means off until the day before.
  8. A day about something else is not a day off: "since Monday", "I was ill on Monday", "move everything
     to Sunday", "I have a test on Monday". "sat" and "sun" alone need a word like "on" ("I sat all day").
  9. Days it can't hold in one range are never guessed: an exception ("except Friday", "Friday is fine"),
     a list with gaps ("Tue and Thu"), or a range longer than MAX_DAYS gives None and `unclear_days` is
     True, so the caller asks, unless `separate_days` can name each day.
     None without `unclear_days` means no day was named: the rest of today.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

MAX_DAYS = 14
_WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DAY = (
    r"(?:day after tomorrow|today|tomorrow|tmrw|aaj|kal|parso|monday|mon|tuesday|tues|tue|wednesday|wed|"
    r"thursday|thurs|thur|thu|friday|fri|saturday|sat|sunday|sun)\b"
)
_LIST = r"\s*(?:,\s*and\b|,|\band\b|\baur\b|&)\s*"
_TO = r"\s*(?:-|–|—|\bto\b|\bthrough\b|\bthru\b|\btill\b|\buntil\b|\bse\b)\s*"
_RANGE = re.compile(rf"\b(?P<first>{_DAY}){_TO}(?P<last>{_DAY})", re.I)
_SEVERAL = re.compile(rf"\b{_DAY}(?:{_LIST}{_DAY})+", re.I)
_UNTIL = re.compile(rf"\b(?:till|until|through)\s+(?P<last>{_DAY})", re.I)
_ONE = re.compile(rf"\b(?P<day>{_DAY})", re.I)
_LENGTH = re.compile(r"\b(?P<lead>next|for)\s+(?P<n>\d{1,2}|two|three|four|five|six|seven)\s+days?\b", re.I)
_BEEN = re.compile(r"\b(?:been|was|were)\b", re.I)
_WEEK = re.compile(r"\b(?P<which>this|next|rest of the|rest of this|the)\s+(?P<what>weekend|week)\b", re.I)
_BACK = re.compile(rf"\bback\s+(?:on\s+|by\s+)?(?P<day>{_DAY})", re.I)

_MONTH = rf"(?P<{{m}}>{'|'.join(_MONTHS)})[a-z]*\b"
_NTH = r"(?:the\s+)?(?P<{d}>\d{{1,2}})(?:st|nd|rd|th)?"
_DATES = re.compile(
    r"\b"
    + _NTH.format(d="d1")
    + rf"(?:\s+{_MONTH.format(m='m1')})?"
    + _TO
    + _NTH.format(d="d2")
    + r"\s+(?:of\s+)?"
    + _MONTH.format(m="m2"),
    re.I,
)
_NTHS = re.compile(
    r"\b(?P<d1>\d{1,2})(?:st|nd|rd|th)" + _TO + r"(?:the\s+)?(?P<d2>\d{1,2})(?:st|nd|rd|th)\b", re.I
)
_DATE = re.compile(r"\b" + _NTH.format(d="d1") + r"\s+(?:of\s+)?" + _MONTH.format(m="m1"), re.I)
_ANY_NTH = re.compile(r"\b\d{1,2}(?:st|nd|rd|th)\b", re.I)

_EXCEPTION = re.compile(
    rf"\b(?:except|but not|not on|apart from)\s+(?:for\s+|on\s+)?{_DAY}"
    rf"|{_DAY}\s+(?:is|will be|works)\s+(?:fine|ok|okay|free|good)\b",
    re.I,
)
# rule 8: days that are not days off, taken out before reading the rest
_NOT_OFF = re.compile(
    rf"\bsince\s+(?:last\s+)?{_DAY}"
    rf"|\b(?:was|were)\b[^,.;]*?\b(?:on\s+|last\s+)?{_DAY}"
    rf"|\b(?:kal|parso)\b[^,.;]*\b(?:tha|thi)\b"
    rf"|\b(?:move|shift|push|postpone|reschedule)\b[^,.;]*?\b(?:to|on)\s+{_DAY}"
    r"|\b(?:have|has|got|there's|there is)\b[^,.;]{0,20}\b(?:exam|test|paper|interview|meeting|flight|class|"
    rf"deadline|appointment|match)\b[^,.;]{{0,12}}?{_DAY}"
    r"|(?<!\bon )(?<!\bthis )(?<!\bnext )(?<!\boff )(?<!\bsick )(?<!\bclear )(?<!\baway )(?<!\bfrom )"
    r"(?<!\btill )(?<!\buntil )(?<!\bto )(?<!\band )(?<![-–—&,] )(?<![-–—&,])\b(?:sat|sun)\b"
    rf"(?!(?:{_LIST}|{_TO}){_DAY})",
    re.I,
)


def days_off(text: str, today: date) -> tuple[date, date] | None:
    """The first and last day the user can't work, both included. None when no day is named, or when
    the days can't be read safely (`unclear_days`)."""
    said = _NOT_OFF.sub(" ", text or "")
    if _EXCEPTION.search(said):
        return None
    if dates := _dates(said, today):
        return _checked(*dates)
    if back := _BACK.search(said):
        return _checked(today, _date_of(back["day"], today) - timedelta(days=1))
    if found := _RANGE.search(said):
        first, last = _date_of(found["first"], today), _date_of(found["last"], today)
        return _checked(first, last if last >= first else last + timedelta(days=7))  # rule 4
    if several := _SEVERAL.search(said):
        days = [_date_of(m["day"], today) for m in _ONE.finditer(several[0])]
        for i in range(1, len(days)):  # "Tue, Wed" said on a Wednesday: next week's Wednesday
            days[i] += timedelta(days=7 if days[i] < days[i - 1] else 0)
        together = all((b - a).days == 1 for a, b in zip(days, days[1:], strict=False))
        return (days[0], days[-1]) if together else None
    if until := _UNTIL.search(said):
        return _checked(today, _date_of(until["last"], today))
    one = _ONE.search(said)
    length = _LENGTH.search(said)
    if length and (length["lead"].lower() == "next" or not _BEEN.search(said)):
        n = _NUMBERS.get(length["n"].lower()) or int(length["n"])
        start = _date_of(one["day"], today) if one else today
        return _checked(start, start + timedelta(days=n - 1)) if n else None
    if one:
        day = _date_of(one["day"], today)
        return (day, day)
    if week := _WEEK.search(said):
        return _week(week["which"].lower(), week["what"].lower(), today)
    return None


def separate_days(text: str, today: date) -> tuple[date, ...]:
    """Single days with gaps between them: "off Tue and Thu" on a Monday. () when there is any doubt:
    an exception, another day elsewhere in the text, or a list that wraps past today ("Tue and Thu" on
    a Wednesday: this Thursday or next?). The caller asks then."""
    said = _NOT_OFF.sub(" ", text or "")
    several = _SEVERAL.search(said)
    if not several or any(
        p.search(said) for p in (_EXCEPTION, _DATE, _ANY_NTH, _BACK, _RANGE, _UNTIL, _WEEK)
    ):
        return ()
    if len(_ONE.findall(said)) != len(_ONE.findall(several[0])) or _LENGTH.search(said):
        return ()
    days = tuple(_date_of(m["day"], today) for m in _ONE.finditer(several[0]))
    return days if all(a < b for a, b in zip(days, days[1:], strict=False)) else ()


def unclear_days(text: str) -> bool:
    """The text names days that days_off can't turn into one range: ask instead of guessing. Only
    meaningful when days_off returned None."""
    said = _NOT_OFF.sub(" ", text or "")
    return any(p.search(said) for p in (_EXCEPTION, _ONE, _DATE, _ANY_NTH, _WEEK, _LENGTH)) and not (
        _BEEN.search(said) and not _ONE.search(said)
    )


def _week(which: str, what: str, today: date) -> tuple[date, date]:
    sunday = today + timedelta(days=6 - today.weekday())
    shift = timedelta(days=7 if which == "next" else 0)
    if what == "weekend":
        return (max(today, sunday - timedelta(days=1) + shift), sunday + shift)
    return (sunday + timedelta(days=1), sunday + shift) if which == "next" else (today, sunday)


def _dates(said: str, today: date) -> tuple[date, date] | None:
    if m := _DATES.search(said):
        last = _next(int(m["d2"]), m["m2"], today)
        first = _next(int(m["d1"]), m["m1"] or m["m2"], today)
        if first and last and last < first:
            last = _next(int(m["d2"]), m["m2"], first)
        return (first, last) if first and last else None
    if m := _NTHS.search(said):
        first = _next(int(m["d1"]), None, today)
        last = _next(int(m["d2"]), None, first) if first else None
        return (first, last) if first and last else None
    if m := _DATE.search(said):
        day = _next(int(m["d1"]), m["m1"], today)
        return (day, day) if day else None
    return None


def _next(day: int, month: str | None, after: date) -> date | None:
    """The first date on or after `after` with this day (and month, when said)."""
    if not 1 <= day <= 31:
        return None
    wanted = _MONTHS.index(month[:3].lower()) + 1 if month else None
    for offset in range(366):
        candidate = after + timedelta(days=offset)
        if candidate.day == day and wanted in (None, candidate.month):
            return candidate
    return None


def _date_of(word: str, today: date) -> date:
    w = word.lower()
    if w in ("today", "aaj"):
        return today
    if w in ("tomorrow", "tmrw", "kal"):
        return today + timedelta(days=1)
    if w in ("day after tomorrow", "parso"):
        return today + timedelta(days=2)
    return today + timedelta(days=(_WEEKDAYS[w[:3]] - today.weekday()) % 7)


def _checked(first: date, last: date) -> tuple[date, date] | None:
    return (first, last) if 1 <= (last - first).days + 1 <= MAX_DAYS else None
