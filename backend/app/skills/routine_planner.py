"""
routine_planner.py — Routine plans: repeating sessions over weeks that slowly get harder
(six-pack, 5 km run, a language, meditation), placed on spread-out days in free time.

Called by: services/plan_service.py (plan shape "routine")
Calls:     skills/time_block.py
Tested in: tests/unit/skills/test_routine_planner.py

The progression is a fixed, tested table, never the model's guess:
  * first-week session length by level (beginner 20, intermediate 30, advanced 45 minutes),
  * +10% per week, never more than 1.5x the first week,
  * every 4th week is an easier week (80%), so the body or mind can recover,
  * lengths are rounded to 5 minutes.
This is a general routine, not medical advice (the plan card shows the health care note).

Rules it guarantees (each one has a test):
  1. Exactly `sessions_per_week` sessions are planned for every week.
  2. Session length never drops except in an easier week, and never passes the cap.
  3. Placed sessions sit inside free slots, at most one per day, and inside their own week.
  4. Sessions that can't be placed are reported, never dropped silently.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.skills.effort_estimator import SkillLevel
from app.skills.time_block import TimeBlock

FIRST_WEEK_MINUTES = {SkillLevel.BEGINNER: 20, SkillLevel.INTERMEDIATE: 30, SkillLevel.ADVANCED: 45}
WEEKLY_INCREASE = 0.10
MAX_GROWTH = 1.5
EASY_WEEK_EVERY = 4
EASY_WEEK_FACTOR = 0.8
ROUND_TO = 5


@dataclass(frozen=True)
class RoutineSession:
    week: int  # 1-based
    index: int  # 1-based within the week
    minutes: int
    easy_week: bool


@dataclass(frozen=True)
class PlacedRoutineSession:
    session: RoutineSession
    block: TimeBlock


@dataclass
class RoutineResult:
    placed: list[PlacedRoutineSession] = field(default_factory=list)
    unplaced: list[RoutineSession] = field(default_factory=list)

    @property
    def needed_minutes(self) -> int:
        return sum(p.session.minutes for p in self.placed) + sum(s.minutes for s in self.unplaced)

    @property
    def leftover_minutes(self) -> int:
        return sum(s.minutes for s in self.unplaced)

    @property
    def fits(self) -> bool:
        return not self.unplaced


def _round(minutes: float) -> int:
    return max(ROUND_TO, int(round(minutes / ROUND_TO)) * ROUND_TO)


def week_minutes(level: SkillLevel, week: int) -> tuple[int, bool]:
    """Session length for a week (1-based) and whether it is an easier week."""
    first = FIRST_WEEK_MINUTES[level]
    cap = int(first * MAX_GROWTH) // ROUND_TO * ROUND_TO  # rounded DOWN, so rounding never passes the cap
    grown = min(_round(first * (1 + WEEKLY_INCREASE) ** (week - 1)), cap)
    easy = week % EASY_WEEK_EVERY == 0
    return (_round(grown * EASY_WEEK_FACTOR) if easy else grown), easy


def progression(
    level: SkillLevel, weeks: int, sessions_per_week: int, session_minutes: int | None = None
) -> list[RoutineSession]:
    """Every session of the routine, week by week (rules 1 and 2). `session_minutes`: the length the
    user asked for ("1 hour a day", skills/time_preference.py) replaces the table's length."""
    if weeks < 1 or sessions_per_week < 1 or sessions_per_week > 7:
        raise ValueError("weeks must be >= 1 and sessions_per_week between 1 and 7")
    sessions: list[RoutineSession] = []
    for week in range(1, weeks + 1):
        minutes, easy = week_minutes(level, week)
        if session_minutes:
            minutes = session_minutes
        sessions.extend(RoutineSession(week, i, minutes, easy) for i in range(1, sessions_per_week + 1))
    return sessions


def place_routine(
    sessions: list[RoutineSession], free_slots: list[TimeBlock], start: datetime
) -> RoutineResult:
    """Spread each week's sessions over different days, using the earliest fitting free time (rule 3)."""
    result = RoutineResult()
    slots = sorted(free_slots)
    used_days: set[object] = set()
    by_week: dict[int, list[RoutineSession]] = {}
    for session in sessions:
        by_week.setdefault(session.week, []).append(session)

    for week, week_sessions in sorted(by_week.items()):
        week_start = start + timedelta(days=7 * (week - 1))
        week_end = week_start + timedelta(days=7)
        count = len(week_sessions)
        for position, session in enumerate(week_sessions):
            target = week_start + timedelta(days=(7 * position) // count)  # spread across the week
            block = _first_fit(slots, used_days, max(target, week_start), week_end, session.minutes)
            if block is None:  # nothing from the target day on: try the whole week
                block = _first_fit(slots, used_days, week_start, week_end, session.minutes)
            if block is None:
                result.unplaced.append(session)
                continue
            used_days.add(block.start.date())
            result.placed.append(PlacedRoutineSession(session, block))
    return result


def _first_fit(
    slots: list[TimeBlock], used_days: set[object], earliest: datetime, latest_end: datetime, minutes: int
) -> TimeBlock | None:
    for slot in slots:
        start = max(slot.start, earliest)
        end = start + timedelta(minutes=minutes)
        if start.date() in used_days or end > slot.end or end > latest_end:
            continue
        return TimeBlock(start, end)
    return None
