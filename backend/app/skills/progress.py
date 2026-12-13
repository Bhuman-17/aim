"""
progress.py — Every number on the Progress screen: cards, burndown vs ideal, planned vs actual, steps.

Called by: services/progress_service.py
Calls:     nothing (pure Python, no I/O)
Tested in: tests/unit/skills/test_progress.py (examples + hypothesis property tests)

Minutes of work count as done like this:
  * a session marked done counts its `actual_minutes`, or its booked length when that is missing;
  * a partial session counts its `actual_minutes`;
  * planned and missed sessions count nothing.
The plan's total is the sum of the steps' estimates (skills/effort_estimator.py), so "how much is
left" never depends on the model. Days are the user's own calendar days (their time zone).

Pace compares the work done with the booked minutes that should be done by now (missed sessions
excluded: their work is booked again); within SLACK_MINUTES is "on track".

Burndown: the ideal line falls evenly from the total on the plan's first day to 0 on the deadline;
the actual line is total minus the work done up to each day, drawn only up to today.
Planned vs actual: per week (Monday first), minutes booked vs minutes done, for the last
`MAX_WEEKS` weeks that have sessions, up to this week.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.skills.trip_extras import day_number

MAX_POINTS = 60  # burndown points; long plans are sampled every few days
MAX_WEEKS = 12
SLACK_MINUTES = 30  # within this of the plan counts as on track


class Pace(StrEnum):
    NOT_STARTED = "not_started"
    ON_TRACK = "on_track"
    AHEAD = "ahead"
    BEHIND = "behind"
    DONE = "done"


@dataclass(frozen=True)
class SessionFact:
    step_position: int
    starts_at: datetime
    ends_at: datetime
    status: str  # planned | done | partial | missed
    actual_minutes: int | None = None

    @property
    def booked_minutes(self) -> int:
        return round((self.ends_at - self.starts_at).total_seconds() / 60)

    @property
    def done_minutes(self) -> int:
        if self.status == "done":
            return max(0, self.actual_minutes if self.actual_minutes is not None else self.booked_minutes)
        if self.status == "partial":
            return max(0, self.actual_minutes or 0)
        return 0


@dataclass(frozen=True)
class StepFact:
    position: int
    title: str
    est_minutes: int


@dataclass(frozen=True)
class Summary:
    total_minutes: int
    done_minutes: int
    left_minutes: int
    percent: int  # 0-100, of the total estimate
    due_minutes: int  # booked minutes that should be done by now
    pace: Pace
    sessions_done: int
    sessions_missed: int
    sessions_left: int
    next_session: datetime | None


@dataclass(frozen=True)
class BurnPoint:
    day: date
    ideal: int
    actual: int | None  # None after today


@dataclass(frozen=True)
class WeekBar:
    week_start: date
    planned: int
    actual: int


@dataclass(frozen=True)
class StepBar:
    position: int
    title: str
    est_minutes: int
    done_minutes: int
    percent: int


def work_steps(steps: Sequence[StepFact], sessions: Sequence[SessionFact], is_trip: bool) -> list[StepFact]:
    """The steps that are work. A trip's "Day N" is a whole day on the calendar, not hours to get done;
    it counts only in older plans that booked a session for it."""
    booked = {s.step_position for s in sessions}
    return [s for s in steps if not is_trip or s.position in booked or day_number(s.title) is None]


def trip_forecast(
    left: int, pace_finish: date | None, sessions: Sequence[SessionFact], last_day: date, now: datetime
) -> tuple[date | None, bool]:
    """(forecast, at risk) for a trip's preparation: never after the trip. Work that is already booked
    finishes with its last session; work that can't be done by the trip's end is a risk, not a later date."""
    if left <= 0:
        return None, False
    upcoming = [s for s in sessions if s.status == "planned" and s.ends_at > now]
    if upcoming and sum(s.booked_minutes for s in upcoming) >= left:
        finish = max(s.ends_at for s in upcoming).astimezone(now.tzinfo).date()
    else:
        finish = pace_finish or last_day
        if pace_finish is None and not upcoming:
            return None, True
    return (finish, False) if finish <= last_day else (None, True)


def summarise(steps: Sequence[StepFact], sessions: Sequence[SessionFact], now: datetime) -> Summary:
    total = sum(s.est_minutes for s in steps)
    done = sum(s.done_minutes for s in sessions)
    # Missed sessions are left out: their work is booked again later (re-planner), so counting them
    # too would count the same work twice.
    due = sum(s.booked_minutes for s in sessions if s.ends_at <= now and s.status != "missed")
    upcoming = sorted(s.starts_at for s in sessions if s.status == "planned" and s.ends_at > now)
    return Summary(
        total_minutes=total,
        done_minutes=done,
        left_minutes=max(0, total - done),
        percent=_percent(done, total),
        due_minutes=due,
        pace=_pace(total, done, due),
        sessions_done=sum(1 for s in sessions if s.status in ("done", "partial")),
        sessions_missed=sum(1 for s in sessions if s.status == "missed"),
        sessions_left=len(upcoming),
        next_session=upcoming[0] if upcoming else None,
    )


def _pace(total: int, done: int, due: int) -> Pace:
    if total > 0 and done >= total:
        return Pace.DONE
    if due == 0 and done == 0:
        return Pace.NOT_STARTED
    if done < due - SLACK_MINUTES:
        return Pace.BEHIND
    if done > due + SLACK_MINUTES:
        return Pace.AHEAD
    return Pace.ON_TRACK


def burndown(
    total: int, start: date, deadline: date, sessions: Sequence[SessionFact], today: date, tz: ZoneInfo
) -> list[BurnPoint]:
    """Remaining minutes per day: ideal straight line vs actual (up to today)."""
    if deadline < start:
        deadline = start
    span = (deadline - start).days
    step = max(1, math.ceil((span + 1) / MAX_POINTS))
    days = [start + timedelta(days=d) for d in range(0, span + 1, step)]
    if days[-1] != deadline:
        days.append(deadline)
    if start <= today <= deadline and today not in days:
        days = sorted([*days, today])

    done_by_day: dict[date, int] = {}
    for s in sessions:
        if s.done_minutes:
            day = s.ends_at.astimezone(tz).date()
            done_by_day[day] = done_by_day.get(day, 0) + s.done_minutes

    points = []
    for day in days:
        ideal = round(total * (1 - (day - start).days / span)) if span else 0
        actual = None
        if day <= today:
            done = sum(m for d, m in done_by_day.items() if d <= day)
            actual = max(0, total - done)
        points.append(BurnPoint(day, max(0, ideal), actual))
    return points


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def planned_vs_actual(sessions: Sequence[SessionFact], today: date, tz: ZoneInfo) -> list[WeekBar]:
    """Minutes booked vs done per week, oldest first, ending with this week."""
    this_week = week_start(today)
    planned: dict[date, int] = {}
    actual: dict[date, int] = {}
    for s in sessions:
        week = week_start(s.starts_at.astimezone(tz).date())
        if week > this_week:
            continue
        planned[week] = planned.get(week, 0) + s.booked_minutes
        actual[week] = actual.get(week, 0) + s.done_minutes
    if not planned:
        return []
    first = max(min(planned), this_week - timedelta(weeks=MAX_WEEKS - 1))
    weeks = []
    week = first
    while week <= this_week:
        weeks.append(WeekBar(week, planned.get(week, 0), actual.get(week, 0)))
        week += timedelta(weeks=1)
    return weeks


def step_progress(steps: Sequence[StepFact], sessions: Sequence[SessionFact]) -> list[StepBar]:
    done: dict[int, int] = {}
    for s in sessions:
        done[s.step_position] = done.get(s.step_position, 0) + s.done_minutes
    return [
        StepBar(
            s.position,
            s.title,
            s.est_minutes,
            done.get(s.position, 0),
            _percent(done.get(s.position, 0), s.est_minutes),
        )
        for s in sorted(steps, key=lambda s: s.position)
    ]


def _percent(part: int, whole: int) -> int:
    if whole <= 0:
        return 0
    return max(0, min(100, math.floor(100 * part / whole)))
