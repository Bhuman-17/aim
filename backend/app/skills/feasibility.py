"""
feasibility.py — Is the plan realistic, at risk or unrealistic, why, and what would fix it?
Also the wellbeing check: is the user's day already too full?

Called by: services/plan_service.py (build_preview: the "Am I realistic?" line on the plan card)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_feasibility.py

Three inputs, the worst one wins:
  1. Time (code): the work needed vs the free time before the date. Short -> unrealistic; less than
     15% spare -> at risk (one missed week and it no longer fits).
  2. Scope (the Critic's LABEL): realistic | at_risk | unrealistic for what the goal asks for (e.g.
     "master all of organic chemistry in 10 days", "half marathon in 4 weeks from zero"), judged
     against the playbook's fixed safe-pace rules. A label and a sentence, never a number.
  3. Wellbeing (code): days where events + sessions already fill more than 11 hours, or the new plan
     adds sessions to such a day -> at least at risk, with a lighter-week suggestion.
The fix is concrete and computed here when it is about time ("add about 4 h a week or move the date
to 12 Feb"); for scope it is the Critic's sentence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

LABELS = ("realistic", "at_risk", "unrealistic")
AT_RISK_SPARE = 0.15  # less spare time than this share of the free time = at risk
OVERLOADED_DAY_MINUTES = 11 * 60  # busy minutes (events + sessions) that make a day too full
OVERLOAD_DAYS = 2  # this many too-full days in the plan window -> a wellbeing warning


@dataclass(frozen=True)
class Feasibility:
    label: str
    reasons: list[str] = field(default_factory=list)
    fix: str | None = None
    wellbeing: str | None = None


def worst(*labels: str | None) -> str:
    known = [label for label in labels if label in LABELS]
    return max(known, key=LABELS.index) if known else "realistic"


def time_label(needed: int, available: int, leftover: int) -> str:
    if leftover > 0 or needed > available:
        return "unrealistic"
    spare = (available - needed) / available if available else 0.0
    return "at_risk" if spare < AT_RISK_SPARE else "realistic"


def _hours(minutes: float) -> str:
    hours = minutes / 60
    return f"{math.ceil(hours)} h" if hours >= 1 else f"{max(15, round(minutes / 15) * 15)} min"


def time_fix(needed: int, available: int, leftover: int, now: datetime, ends_on: datetime) -> str | None:
    """A concrete fix when the work doesn't fit: extra hours a week, or a later date."""
    short = max(leftover, needed - available)
    if short <= 0:
        return None
    days = max(1, (ends_on - now).days)
    weeks = max(1.0, days / 7)
    per_week = short / weeks
    if available > 0:
        later = ends_on + timedelta(days=math.ceil(days * short / available))
        return (
            f"Add about {_hours(per_week)} a week, or move the date to about "
            f"{later.day} {later:%b %Y}, or drop optional steps."
        )
    return "There is no free time before the date: free up time in your calendar or choose a later date."


def overloaded_days(busy_minutes_by_day: dict[date, int]) -> list[date]:
    return sorted(d for d, minutes in busy_minutes_by_day.items() if minutes > OVERLOADED_DAY_MINUTES)


def wellbeing_note(busy_minutes_by_day: dict[date, int]) -> str | None:
    days = overloaded_days(busy_minutes_by_day)
    if len(days) < OVERLOAD_DAYS:
        return None
    peak = max(busy_minutes_by_day[d] for d in days)
    return (
        f"Your days are already very full ({len(days)} days with more than 11 h booked, up to "
        f"{_hours(peak)}). Consider a lighter week: start smaller, or move something else first, "
        "and keep time to sleep and rest."
    )


def assess(
    needed: int,
    available: int,
    leftover: int,
    now: datetime,
    ends_on: datetime,
    scope_label: str | None = None,
    scope_reason: str | None = None,
    scope_fix: str | None = None,
    busy_minutes_by_day: dict[date, int] | None = None,
) -> Feasibility:
    reasons: list[str] = []
    by_time = time_label(needed, available, leftover)
    if by_time == "unrealistic":
        reasons.append(
            f"It needs about {_hours(needed)} of work but you have about {_hours(available)} "
            "free before the date."
        )
    elif by_time == "at_risk":
        reasons.append("It fits, but with little spare time: a missed week would put it at risk.")
    scope = scope_label if scope_label in LABELS else None
    if scope and scope != "realistic" and scope_reason:
        reasons.append(scope_reason.strip())
    wellbeing = wellbeing_note(busy_minutes_by_day or {})
    label = worst(by_time, scope, "at_risk" if wellbeing else None)
    fix = time_fix(needed, available, leftover, now, ends_on) if by_time == "unrealistic" else None
    if fix is None and label != "realistic":
        fix = (scope_fix or "").strip() or (wellbeing and "Start with a lighter week.") or None
    return Feasibility(label=label, reasons=reasons, fix=fix, wellbeing=wellbeing)
