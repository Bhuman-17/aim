"""
life_areas.py — The six life areas a personal goal belongs to, and the numbers Today and Insights show
about them: time per area this week, a balance warning, a 12-week consistency heatmap, the streak and
a forecast finish date per plan.

Called by: agents/curriculum_agent.py (a draft's area), services/plan_service.py (the booked goal's
           area), services/progress_service.py (balance, heatmap, streak, forecast)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_life_areas.py

The model never picks a number here, and never picks the area either: area_for() reads the goal's
domain words, then the playbook the Router chose, and falls back to Personal. The user can change a
goal's area and rename any area (preferences.area_names, migration 0020).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

AREAS: tuple[str, ...] = ("office", "learning", "travel", "fitness", "family", "personal")
DEFAULT_NAMES: dict[str, str] = {
    "office": "Office",
    "learning": "Learning",
    "travel": "Travel",
    "fitness": "Fitness",
    "family": "Family",
    "personal": "Personal",
}
MAX_NAME = 24

# Domain words first (the goal's own words), most specific first.
_WORDS: list[tuple[str, re.Pattern[str]]] = [
    (
        "travel",
        re.compile(r"\b(trip|travel|holiday|vacation|tour|itinerary|visa|flight|trek|honeymoon)\b", re.I),
    ),
    (
        "fitness",
        re.compile(
            r"\b(fitness|run(ning)?|5k|10k|marathon|gym|workout|yoga|weight|six-?pack|swim|cycling|health)\b",
            re.I,
        ),
    ),
    (
        "learning",
        re.compile(
            r"\b(exam|study|gate|upsc|cat|jee|neet|course|learn(ing)?|language|thesis|certification|school|college)\b",
            re.I,
        ),
    ),
    (
        "office",
        re.compile(
            r"\b(office|work|client|deliverable|job|career|project|launch|interview|business|startup|team|meeting)\b",
            re.I,
        ),
    ),
    (
        "family",
        re.compile(
            r"\b(wedding|family|parents?|kids?|child(ren)?|birthday|anniversary|baby|home|moving|house)\b",
            re.I,
        ),
    ),
]
_PLAYBOOK: dict[str, str] = {
    "travel": "travel",
    "fitness": "fitness",
    "exam": "learning",
    "career": "office",
    "project": "office",
    "event": "family",
    "money": "personal",
    "habit": "personal",
}


def area_for(domain: str | None, playbooks: Iterable[str] = (), title: str | None = None) -> str:
    """The life area of a goal: its domain (and title) words, then the playbook, else personal."""
    found = area_in_text(" ".join(t for t in (domain, title) if t))
    if found:
        return found
    for name in playbooks:
        if name in _PLAYBOOK:
            return _PLAYBOOK[name]
    return "personal"


def area_in_text(text: str) -> str | None:
    """The area whose words the text uses ("AIm 10K Training Guide" -> fitness); None when none."""
    for area, words in _WORDS:
        if text and words.search(text):
            return area
    return None


def clean_names(names: Mapping[str, str] | None) -> dict[str, str]:
    """User renames, kept only for known areas, trimmed; an empty name means the default again."""
    out: dict[str, str] = {}
    for key, value in (names or {}).items():
        name = " ".join(str(value).split())[:MAX_NAME]
        if key in AREAS and name and name != DEFAULT_NAMES[key]:
            out[key] = name
    return out


# ---------------------------------------------------------------- numbers for Today and Insights


@dataclass(frozen=True)
class AreaSession:
    area: str
    starts_at: datetime
    booked_minutes: int
    done_minutes: int  # 0 unless done or partly done
    status: str  # planned | done | partial | missed


@dataclass(frozen=True)
class AreaWeek:
    area: str
    planned_minutes: int
    done_minutes: int
    due_minutes: int  # planned for the part of the week that has already passed


@dataclass(frozen=True)
class BalanceWarning:
    busy_area: str
    busy_share: int  # % of this week's planned time
    slipping_area: str
    slipping_done: int  # minutes done of...
    slipping_due: int  # ...the minutes that were due by now


BUSY_SHARE = 50  # one area holding at least half the week's planned time...
BUSY_MIN_MINUTES = 180  # ...and at least 3 hours of it
SLIPPING_RATIO = 0.5  # another area with less than half of its due work done


def week_bounds(today: date) -> tuple[date, date]:
    """Monday..Sunday of the week holding `today`."""
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6)


def area_week(sessions: Iterable[AreaSession], now: datetime, tz: ZoneInfo) -> list[AreaWeek]:
    """Planned / done / due minutes per area for this Monday-to-Sunday week, in AREAS order."""
    start, end = week_bounds(now.astimezone(tz).date())
    planned: dict[str, int] = {}
    done: dict[str, int] = {}
    due: dict[str, int] = {}
    for s in sessions:
        day = s.starts_at.astimezone(tz).date()
        if not start <= day <= end:
            continue
        planned[s.area] = planned.get(s.area, 0) + s.booked_minutes
        done[s.area] = done.get(s.area, 0) + s.done_minutes
        if s.starts_at <= now:
            due[s.area] = due.get(s.area, 0) + s.booked_minutes
    return [
        AreaWeek(a, planned.get(a, 0), done.get(a, 0), due.get(a, 0))
        for a in AREAS
        if planned.get(a) or done.get(a)
    ]


def balance_warning(week: list[AreaWeek]) -> BalanceWarning | None:
    """One area takes most of the week while another one slips; None when the week looks balanced."""
    total = sum(w.planned_minutes for w in week)
    if total <= 0:
        return None
    busy = max(week, key=lambda w: w.planned_minutes)
    share = math.floor(100 * busy.planned_minutes / total)
    if share < BUSY_SHARE or busy.planned_minutes < BUSY_MIN_MINUTES:
        return None
    slipping = [
        w
        for w in week
        if w.area != busy.area and w.due_minutes > 0 and w.done_minutes < SLIPPING_RATIO * w.due_minutes
    ]
    if not slipping:
        return None
    worst = min(slipping, key=lambda w: w.done_minutes / w.due_minutes)
    return BalanceWarning(busy.area, share, worst.area, worst.done_minutes, worst.due_minutes)


HEATMAP_DAYS = 84  # 12 weeks


def daily_done(
    sessions: Iterable[AreaSession], today: date, tz: ZoneInfo, days: int = HEATMAP_DAYS
) -> list[tuple[date, int]]:
    """Minutes done per day for the last `days` days, oldest first (today included)."""
    first = today - timedelta(days=days - 1)
    minutes: dict[date, int] = {}
    for s in sessions:
        day = s.starts_at.astimezone(tz).date()
        if first <= day <= today and s.done_minutes > 0:
            minutes[day] = minutes.get(day, 0) + s.done_minutes
    return [(first + timedelta(days=i), minutes.get(first + timedelta(days=i), 0)) for i in range(days)]


def streak(days: list[tuple[date, int]]) -> int:
    """Days in a row with some work done, ending today (or yesterday, when today isn't done yet)."""
    if not days:
        return 0
    values = [m for _, m in days]
    if values[-1] == 0:
        values = values[:-1]
    count = 0
    for m in reversed(values):
        if m <= 0:
            break
        count += 1
    return count


def best_streak(days: list[tuple[date, int]]) -> int:
    """The longest run of days in a row with some work done, inside the given days."""
    best = run = 0
    for _, minutes in days:
        run = run + 1 if minutes > 0 else 0
        best = max(best, run)
    return best


def week_sessions(sessions: Iterable[AreaSession], now: datetime, tz: ZoneInfo) -> tuple[int, int]:
    """This Monday-to-Sunday week: (sessions done or partly done, sessions due so far)."""
    start, end = week_bounds(now.astimezone(tz).date())
    done = due = 0
    for s in sessions:
        day = s.starts_at.astimezone(tz).date()
        if not start <= day <= end or s.starts_at > now:
            continue
        due += 1
        done += s.status in ("done", "partial")
    return done, due


def points_behind(total: int, done: int, ideal_left_today: int | None) -> int:
    """How many percentage points the work done is behind (+) or ahead of (-) the ideal line today."""
    if total <= 0 or ideal_left_today is None:
        return 0
    ideal_done = 100 * (total - ideal_left_today) / total
    return round(ideal_done - 100 * done / total)


def forecast_finish(total: int, done: int, start: date, today: date) -> date | None:
    """At the pace so far, the day the work would be finished; None before any work or when done."""
    if total <= 0 or done <= 0 or done >= total:
        return None
    elapsed = max(1, (today - start).days + 1)
    per_day = done / elapsed
    return today + timedelta(days=math.ceil((total - done) / per_day))
