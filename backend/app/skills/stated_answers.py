"""
stated_answers.py — Turns what the user ALREADY SAID (dates, level, how often, how many weeks) into
answers for the fixed questions, after checking each value; flags dates in the past.

Called by: agents/clarifier_agent.py
Calls:     skills/plan_inputs.py (question ids, options, limits)
Tested in: tests/unit/skills/test_stated_answers.py

The Clarifier model only COPIES values out of the user's message; this skill decides whether they are
usable, so a wrong or impossible value is asked about instead of planned with:
  * a date today or in the past -> a question "That date has passed. Which date did you mean?" with
    the same day next year as the first option (golden G048: "5 December 2026" on 9 Dec 2026);
  * a date more than two years ahead, or an end date before the start -> ignored (the fixed question
    is asked normally);
  * level / sessions per week / weeks outside the allowed range -> ignored.

Relative time ("in 30 days", "6 weeks", "within a year", "by the end of this month") is copied by the
model as a NUMBER and a unit (in_days / in_weeks / in_months / end_of); this skill turns it into the
date (today + N; "by tonight" is today, the one same-day deadline accepted) and, for routines, the
number of weeks, so the user is not asked for a deadline they already gave and the model never
computes a date. When the model left those empty, a duration fact it
extracted ("duration_days": "30") is used the same way.
"""

from __future__ import annotations

import calendar
import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.skills.plan_inputs import (
    MAX_DAYS_AHEAD,
    MAX_SESSIONS_PER_WEEK,
    MAX_WEEKS,
    REQUIRED_BY_SHAPE,
    Option,
    Question,
    QuestionKind,
    Shape,
    scheduling_shape,
)

LEVELS = ("beginner", "intermediate", "advanced")
DEFAULT_LEVEL = "intermediate"  # used when a playbook does not need the question (e.g. a habit)


@dataclass
class Prefill:
    answers: dict[str, str] = field(default_factory=dict)
    questions: list[Question] = field(default_factory=list)  # asked FIRST (past dates)


def _date(raw: str | None) -> date | None:
    try:
        return date.fromisoformat((raw or "").strip()[:10])
    except ValueError:
        return None


def _day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def _next_year(value: date, today: date | None = None) -> date:
    """The same day and month a year later; with `today`, the first such day AFTER today
    ("3 Mar 2025" asked on 12 Dec 2026 -> 3 Mar 2027, not the also-past 3 Mar 2026: user test T10)."""
    year = value.year + 1
    while True:
        try:
            nxt = value.replace(year=year)
        except ValueError:  # 29 Feb
            nxt = value.replace(year=year, day=28)
        if today is None or nxt > today:
            return nxt
        year += 1


_UNIT_DAYS = {"days": 1, "weeks": 7}
_LEADING_INT = re.compile(r"^\s*(\d{1,4})")
_DURATION_FACTS = (("duration_days", "days"), ("duration_weeks", "weeks"), ("duration_months", "months"))


def _int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    match = _LEADING_INT.match(str(value or ""))
    return int(match.group(1)) if match else None


def _add_months(value: date, months: int) -> date:
    month0 = value.month - 1 + months
    year, month = value.year + month0 // 12, month0 % 12 + 1
    return value.replace(year=year, month=month, day=min(value.day, calendar.monthrange(year, month)[1]))


def relative_end(
    stated: dict[str, object], today: date, extracted: dict[str, str] | None = None
) -> date | None:
    """The date a relative time ("in 30 days", "by the end of this month") points at, or None."""
    end_of = str(stated.get("end_of") or (extracted or {}).get("end_of") or "").strip().lower()
    if end_of == "day":  # "by tonight", "by today", "by end of day"
        return today
    if end_of == "week":
        return today + timedelta(days=6 - today.weekday() or 7)
    if end_of == "month":
        return today.replace(day=calendar.monthrange(today.year, today.month)[1])
    if end_of == "year":
        return today.replace(month=12, day=31)
    amounts = [(_int(stated.get(f"in_{unit}")), unit) for unit in ("days", "weeks", "months")]
    if not any(n for n, _ in amounts) and extracted:
        amounts = [(_int(extracted.get(key)), unit) for key, unit in _DURATION_FACTS]
    for amount, unit in amounts:
        if amount is not None and amount > 0:
            if unit == "months":
                return _add_months(today, amount) if amount <= 24 else None
            days = amount * _UNIT_DAYS[unit]
            return today + timedelta(days=days) if days <= MAX_DAYS_AHEAD else None
    return None


_DAILY = re.compile(
    r"\b(?:a|per|each|every)\s+day\b|\bdaily\b|\beveryday\b|\broz(?:ana)?\b|\bhar\s+din\b", re.I
)


def _says_daily(extracted: dict[str, str] | None) -> bool:
    """The user said they'll do it every day ("1 hour a day", "roz 30 min", "daily")."""
    return any(_DAILY.search(f"{k.replace('_', ' ')} {v}") for k, v in (extracted or {}).items() if v)


def prefill(
    shape: Shape,
    stated: dict[str, object],
    today: date,
    skip: set[str] | None = None,
    extracted: dict[str, str] | None = None,
    defaults: dict[str, str] | None = None,
) -> Prefill:
    """Answers for the fixed questions from what was said; defaults (a playbook's, e.g. a habit's
    first 4 weeks) fill only what the user did not say."""
    out = Prefill()
    required = REQUIRED_BY_SHAPE[scheduling_shape(shape)]
    date_id = "deadline" if "deadline" in required else "fixed_date"

    start = _date(stated.get("date"))  # type: ignore[arg-type]
    # a trip's length ("10-day honeymoon") is not a deadline: relative time is for the other shapes
    relative = None if shape == Shape.ITINERARY else relative_end(stated, today, extracted)
    if start is None and relative is not None and relative > today:
        start = relative
    tonight = relative == today and shape != Shape.ITINERARY  # "by tonight": today is the deadline
    if start is None and tonight:
        start = today
    end = _date(stated.get("end_date"))  # type: ignore[arg-type]
    if start is not None:
        if start < today or (start == today and not tonight):
            suggestion = _next_year(start, today)
            out.questions.append(
                Question(
                    date_id,
                    f"{_day(start)} has already passed (today is {_day(today)}). Which date did you mean?",
                    QuestionKind.DATE,
                    [Option(_day(suggestion), suggestion.isoformat())],
                )
            )
        elif (start - today).days <= MAX_DAYS_AHEAD and (end is None or end >= start):
            out.answers["deadline"] = start.isoformat()
            out.answers["fixed_date"] = start.isoformat()
            if end is not None:
                out.answers["end_date"] = end.isoformat()

    level = str(stated.get("level") or "").strip().lower()
    if level in LEVELS:
        out.answers["level"] = level
    elif "level" in (skip or set()):
        out.answers["level"] = DEFAULT_LEVEL

    for key, high in (("sessions_per_week", MAX_SESSIONS_PER_WEEK), ("weeks", MAX_WEEKS)):
        value = stated.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= high:
            out.answers[key] = str(value)
    if "sessions_per_week" in required and "sessions_per_week" not in out.answers and _says_daily(extracted):
        out.answers["sessions_per_week"] = str(MAX_SESSIONS_PER_WEEK)  # "1 hour a day", "roz", "daily"
    if "weeks" not in out.answers and relative is not None and relative > today:
        weeks = math.ceil((relative - today).days / 7)
        if 1 <= weeks <= MAX_WEEKS:
            out.answers["weeks"] = str(weeks)
    for key, value in (defaults or {}).items():
        out.answers.setdefault(key, value)
    return out
