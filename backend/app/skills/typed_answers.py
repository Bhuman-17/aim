"""
typed_answers.py — Reads what people TYPE into the fixed questions ("in 1 month", "for a week", "2 din",
"3-4 times", "this weekend") and turns it into the value the planner needs, so a typed answer is never
asked again and never breaks the plan.

Called by: agents/clarifier_agent.py (ask_questions), skills/stated_answers.py (weekend, months -> weeks)
Calls:     skills/plan_inputs.py (question ids, limits, level words)
Tested in: tests/unit/skills/test_typed_answers.py

Found on production (12 Dec 2026): "In 1 month" typed for "For how long, to start with?" was asked again
and then ended in "Something went wrong". Rules:
  * a length becomes whole weeks (a month is 4 weeks, 2 months 9, a few days 1), kept within 1-52;
  * a time from now becomes its date; "this weekend" is the coming Saturday (today, when it is the weekend);
  * how long / how often / level that still can't be read get the gentle default below, never a second
    round of the same question;
  * a date can't be assumed, so only an unreadable date is asked once more, with a clearer question.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from app.skills.plan_inputs import (
    MAX_DAYS_AHEAD,
    MAX_SESSIONS_PER_WEEK,
    MAX_WEEKS,
    InvalidAnswerError,
    parse_level,
)

DATE_IDS = frozenset({"deadline", "fixed_date"})
DEFAULTS = {"weeks": "4", "sessions_per_week": "3", "level": "intermediate"}  # the first tap options' middle
UNREADABLE_DATE = "I couldn't read that as a date. Which day is it? Pick one, or type it like 25 Dec."

_WORDS = {
    **{"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7},
    **{"eight": 8, "nine": 9, "ten": 10, "twelve": 12, "couple of": 2, "few": 3},
    **{"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6},
    **{"saat": 7, "aath": 8, "das": 10},
}
_UNITS = {"day": "day", "din": "day", "week": "week", "wk": "week", "haft": "week", "month": "month"}
_UNITS |= {"mahin": "month", "mahein": "month", "year": "year", "saal": "year"}
_NUMBER = r"\d{1,3}|" + "|".join(sorted(map(re.escape, _WORDS), key=len, reverse=True))
DURATION = re.compile(
    rf"\b(?:a\s+)?(?P<n>{_NUMBER})\s*[-]?\s*"
    r"(?P<unit>days?|din|weeks?|wks?|haft[ae]|hafton|months?|mahin[ae]|mahino|maheine|mahein[ae]|years?|saal)\b",
    re.I,
)
# "3 days a week", "twice a week", "hafte me 3 din": how often, not how long
_FREQUENCY = re.compile(
    r"\b(?:times?|days?|sessions?|din|baar|once|twice|thrice)\s*(?:a|per|each|every|in\s+a|/)\s*(?:week|wk|month)\b"
    r"|\b(?:haft[ae]|week|mahin[ae])\s+(?:me|mein)\s+\w+\s+(?:din|baar|days?|times?)\b",
    re.I,
)
_HALF_YEAR = re.compile(r"\bhalf\s+(?:a\s+)?year\b", re.I)
_FORTNIGHT = re.compile(r"\bfortnight\b", re.I)
_NEXT_UNIT = re.compile(r"\b(?:next|agle|agla)\s+(?P<unit>week|haft[ae]|month|mahin[ae])\b", re.I)
_EVERY_DAY = re.compile(r"\b(?:every\s*day|daily|roz(?:ana)?|har\s+din|all\s+(?:7|seven)\s+days)\b", re.I)
_ONCE = {"once": 1, "twice": 2, "thrice": 3}
_WEEKEND = re.compile(
    r"\b(?:(?P<which>this|next|coming|upcoming|the|my|our|is|iss|agle|agla)\s+)?(?:coming\s+)?week\s?end\b(?!s)",
    re.I,
)
_NOT_A_DATE = re.compile(
    r"\b(?:every|each|on|per|any|long|last|previous|a|har)\s+(?:long\s+)?week\s?end\b|\bweek\s?end\s+"
    r"(?:sessions?|only|classes|batch|mornings?|evenings?)\b|\bweek\s?end\b[^.?!]{0,20}\b(?:in|of)\s+"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",
    re.I,
)
_DAY_WORDS = {
    "today": 0,
    "aaj": 0,
    "tonight": 0,
    "tomorrow": 1,
    "kal": 1,
    "parso": 2,
    "day after tomorrow": 2,
}
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = tuple(m.lower() for m in calendar.month_abbr)
_MONTH_NAME = "(?:" + "|".join(m for m in _MONTHS if m) + ")[a-z]*"
_DAY_MONTH = re.compile(
    r"\b(?P<d1>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m1>" + _MONTH_NAME + r")\b(?:,?\s+(?P<y1>20\d\d))?"
    r"|\b(?P<m2>" + _MONTH_NAME + r")\s+(?P<d2>\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(?P<y2>20\d\d))?",
    re.I,
)
_SLASHED = re.compile(
    r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](20\d\d|\d\d))?\b"
)  # 25/12 or 25-12-2026 (day first)


def duration(text: str) -> tuple[int, str] | None:
    """(amount, "day" | "week" | "month") in the text: "In 1 month", "for a week", "2 din"; or None."""
    text = _FREQUENCY.sub(" ", text)
    if _HALF_YEAR.search(text):
        return 6, "month"
    if _FORTNIGHT.search(text):
        return 2, "week"
    match = DURATION.search(text)
    if not match:
        return None
    raw = match["n"].lower()
    amount = int(raw) if raw.isdigit() else _WORDS[raw]
    word = match["unit"].lower()
    unit = next(u for start, u in _UNITS.items() if word.startswith(start))
    if amount < 1:
        return None
    return (amount * 12, "month") if unit == "year" else (amount, unit)


def weeks_of(amount: int, unit: str) -> int:
    """A length in whole weeks, as people mean it: a month is 4 weeks, 3 months 13, a few days 1."""
    weeks = {"day": amount / 7, "week": float(amount), "month": amount * 52 / 12}[unit]
    return min(MAX_WEEKS, max(1, round(weeks)))


EVENING_HOUR = 18  # from 6 pm a weekend day counts as over


def weekend_is_over(text: str, today: date, evening: bool) -> bool:
    """ "Plan my weekend" said on Sunday evening: nothing is left of it (next weekend is offered)."""
    match = _WEEKEND.search(text)
    if not match or _NOT_A_DATE.search(text) or (match["which"] or "").lower() in ("next", "agle", "agla"):
        return False
    return evening and today.weekday() == 6


def weekend(text: str, today: date, evening: bool = False) -> tuple[date, date] | None:
    """(Saturday, Sunday) of "this weekend", "plan my weekend", "next weekend". Today counts when it is
    already the weekend, but not from 6 pm (`evening`): Saturday evening leaves Sunday, Sunday evening
    the next weekend. None for "every weekend", "weekend sessions", "a weekend in January"."""
    match = _WEEKEND.search(text)
    if not match or _NOT_A_DATE.search(text):
        return None
    sunday = today + timedelta(days=6 - today.weekday())
    if (match["which"] or "").lower() in ("next", "agle", "agla"):
        sunday += timedelta(days=7)
    elif evening and today.weekday() >= 5:
        today += timedelta(days=1)  # Saturday's evening: Sunday is left; Sunday's: the next weekend
        sunday = today + timedelta(days=6 - today.weekday())
    return max(today, sunday - timedelta(days=1)), sunday


_PLAN_WEEKEND = re.compile(
    r"\b(?:plan|organi[sz]e|sort)\s+(?:(?:out|me|my|our|us|the|this|next|coming|a|an|fun|nice|good|relaxing|"
    r"relaxed|something|for|is|iss)\s+)*week\s?end\b(?!\s+(?:trip|getaway|in|to)\b)"
    r"|\bweek\s?end\s+(?:(?:ka|ke\s+liye|kuch)\s+)*plan\b",
    re.I,
)


def weekend_plan(text: str, today: date, evening: bool = False) -> tuple[date, date] | None:
    """The two days when the goal IS the weekend ("plan my weekend", "weekend ka plan banao"): a day-by-day
    plan of Saturday and Sunday, never a routine over weeks. None for everything else."""
    return weekend(text, today, evening) if _PLAN_WEEKEND.search(text) else None


def _add_months(value: date, months: int) -> date:
    month0 = value.month - 1 + months
    year, month = value.year + month0 // 12, month0 % 12 + 1
    return value.replace(year=year, month=month, day=min(value.day, calendar.monthrange(year, month)[1]))


def _after(amount: int, unit: str, today: date) -> date:
    if unit == "month":
        return _add_months(today, min(amount, 25))
    return today + timedelta(days=min(amount * (7 if unit == "week" else 1), MAX_DAYS_AHEAD + 1))


def _calendar_date(text: str, today: date) -> date | None:
    """ "25 Dec", "March 3rd 2027", "25/12": the next such day (or that year's)."""
    if match := _DAY_MONTH.search(text):
        month = _MONTHS.index((match["m1"] or match["m2"])[:3].lower())
        return _next(int(match["d1"] or match["d2"]), month, match["y1"] or match["y2"], today)
    slashed = _SLASHED.search(text)
    if slashed and 1 <= int(slashed[2]) <= 12:
        return _next(int(slashed[1]), int(slashed[2]), slashed[3], today)
    return None


def _next(day: int, month: int, year: str | None, today: date) -> date | None:
    years = [int(year) + (2000 if int(year) < 100 else 0)] if year else range(today.year, today.year + 5)
    for candidate in years:
        try:
            value = date(candidate, month, day)
        except ValueError:
            continue
        if year or value >= today:
            return value
    return None


def read_date(text: str, today: date) -> date | None:
    """The day a typed answer means ("2026-12-25", "25 Dec", "kal", "Friday", "in 1 month"), or None."""
    said = text.strip().lower()
    try:
        return date.fromisoformat(said[:10])
    except ValueError:
        pass
    if (exact := _calendar_date(said, today)) is not None:
        return exact
    for word in sorted(_DAY_WORDS, key=len, reverse=True):
        if re.search(rf"\b{word}\b", said):
            return today + timedelta(days=_DAY_WORDS[word])
    if (days := weekend(said, today)) is not None:
        return days[0]
    if (length := duration(said)) is not None:
        return _after(*length, today)
    if match := _NEXT_UNIT.search(said):
        return _after(1, "month" if match["unit"].startswith("m") else "week", today)
    for number, name in enumerate(_WEEKDAYS):
        if re.search(rf"\b{name[:3]}(?:{name[3:]})?\b", said):
            return today + timedelta(days=(number - today.weekday()) % 7 or 7)
    return None


def _count(text: str, high: int) -> int | None:
    match = re.search(r"\d{1,3}", text)
    if match:
        return min(high, int(match.group(0))) or None
    for word, number in {**_ONCE, **_WORDS}.items():
        if len(word) > 2 and re.search(rf"\b{word}\b", text):
            return min(high, number)
    return None


def settle(question_id: str, raw: str, today: date) -> str | None:
    """The planner's value for a typed (or tapped) answer to a fixed question. None only for a date that
    can't be read or used; answers to other questions come back unchanged."""
    text = raw.strip()
    low = text.lower()
    if question_id == "weeks":
        if text.isdigit():
            return str(min(MAX_WEEKS, max(1, int(text))))
        length = duration(low)
        if length is None and (match := _NEXT_UNIT.search(low)):
            length = (1, "month" if match["unit"].startswith("m") else "week")
        if length is not None:
            return str(weeks_of(*length))
        until = read_date(low, today)
        if until is not None and until > today:
            return str(min(MAX_WEEKS, max(1, round((until - today).days / 7))))
        return str(_count(low, MAX_WEEKS) or DEFAULTS["weeks"])
    if question_id == "sessions_per_week":
        if _EVERY_DAY.search(low):
            return str(MAX_SESSIONS_PER_WEEK)
        return str(_count(low, MAX_SESSIONS_PER_WEEK) or DEFAULTS["sessions_per_week"])
    if question_id == "level":
        try:
            return parse_level(text).value
        except InvalidAnswerError:
            return DEFAULTS["level"]
    if question_id in DATE_IDS:
        day = read_date(text, today)
        usable = day is not None and today <= day <= today + timedelta(days=MAX_DAYS_AHEAD)
        return day.isoformat() if day is not None and usable else None
    return text
