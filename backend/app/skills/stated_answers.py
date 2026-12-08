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
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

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


def _next_year(value: date) -> date:
    try:
        return value.replace(year=value.year + 1)
    except ValueError:  # 29 Feb
        return value.replace(year=value.year + 1, day=28)


def prefill(shape: Shape, stated: dict[str, object], today: date, skip: set[str] | None = None) -> Prefill:
    out = Prefill()
    required = REQUIRED_BY_SHAPE[scheduling_shape(shape)]
    date_id = "deadline" if "deadline" in required else "fixed_date"

    start = _date(stated.get("date"))  # type: ignore[arg-type]
    end = _date(stated.get("end_date"))  # type: ignore[arg-type]
    if start is not None:
        if start <= today:
            suggestion = _next_year(start)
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
    return out
