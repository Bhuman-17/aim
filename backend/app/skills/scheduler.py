"""
scheduler.py — Places a goal's steps into free time, in order, before the deadline.

Called by: services/plan_service.py (to build the timetable preview the user approves)
Calls:     skills/time_block.py
Tested in: tests/unit/skills/test_scheduler.py

Rules it guarantees (each one has a test):
  1. Sessions never overlap each other or any busy time (they only use the free slots given).
  2. Steps are done in order: step 2 never starts before step 1's last session ends.
  3. Nothing is booked after the deadline.
  4. Session length follows the user's focus level (fixes the old bug where every session was 30 min).
  5. At most `max_sessions_per_day` sessions per day for one goal, so a goal can't eat a whole day.
  6. With `daily_minutes` (weekday 0=Mon -> minutes, from what the user said: "only 2 hours a day"),
     never more than that on that weekday; the last session of a day may be shorter to fill it.
  6. If the plan doesn't fit, it says exactly how many minutes are left over instead of failing silently.
  7. A step with `latest_end` (countdown plans) is never booked after that moment.
  8. With `weekly_minutes` ("about 15 hours a week"), never more than that in one calendar week
     (Monday to Sunday); the last session of a week may be shorter to fill it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum

from app.skills.time_block import TimeBlock


class FocusLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


SESSION_MINUTES_BY_FOCUS = {FocusLevel.LOW: 30, FocusLevel.MEDIUM: 60, FocusLevel.HIGH: 90}
SHORTEST_SESSION_MINUTES = 15


@dataclass(frozen=True)
class StepToSchedule:
    """One step of a goal. Steps are passed to the scheduler already in prerequisite order."""

    step_id: str
    title: str
    minutes: int
    latest_end: datetime | None = None  # countdown plans: this step must be finished by then
    earliest_start: datetime | None = None  # countdown plans: a "final" task doesn't start months early


@dataclass(frozen=True)
class SchedulingRules:
    session_minutes: int = 60
    min_session_minutes: int = 30
    max_sessions_per_day: int = 2
    break_minutes: int = 10
    daily_minutes: Mapping[int, int] | None = None  # weekday -> the most minutes that day (rule 6)
    weekly_minutes: int | None = None  # the most minutes in one Monday-to-Sunday week (rule 8)


@dataclass(frozen=True)
class ScheduledSession:
    step_id: str
    title: str
    block: TimeBlock


@dataclass
class ScheduleResult:
    sessions: list[ScheduledSession] = field(default_factory=list)
    unscheduled_minutes: dict[str, int] = field(default_factory=dict)
    needed_minutes: int = 0
    available_minutes: int = 0

    @property
    def leftover_minutes(self) -> int:
        return sum(self.unscheduled_minutes.values())

    @property
    def fits(self) -> bool:
        return self.leftover_minutes == 0


def rules_for_focus(focus: FocusLevel, max_sessions_per_day: int = 2) -> SchedulingRules:
    """Build scheduling rules from the user's focus level."""
    session = SESSION_MINUTES_BY_FOCUS[focus]
    return SchedulingRules(
        session_minutes=session,
        min_session_minutes=min(30, session),
        max_sessions_per_day=max_sessions_per_day,
    )


def schedule_steps(
    steps: list[StepToSchedule],
    free_slots: list[TimeBlock],
    rules: SchedulingRules,
    deadline: datetime,
) -> ScheduleResult:
    """Greedy, in-order placement: each session goes into the earliest slot that can hold it."""
    slots = sorted(slot for slot in free_slots if slot.start < deadline)
    result = ScheduleResult(
        needed_minutes=sum(step.minutes for step in steps),
        available_minutes=usable_minutes([_clip_to_deadline(slot, deadline) for slot in slots], rules),
    )
    sessions_per_day: dict[date, int] = {}
    minutes_per_day: dict[date, int] = {}
    earliest_start = slots[0].start if slots else deadline
    blocked = False  # once a step can't be finished, later steps can't start (order rule)

    for step in steps:
        if blocked:
            result.unscheduled_minutes[step.step_id] = step.minutes
            continue

        remaining = step.minutes
        step_deadline = min(deadline, step.latest_end) if step.latest_end else deadline
        while remaining > 0:
            step_start = max(earliest_start, step.earliest_start) if step.earliest_start else earliest_start
            placed = _place_one_session(
                slots, sessions_per_day, step_start, step_deadline, rules, remaining, minutes_per_day
            )
            if placed is None:
                result.unscheduled_minutes[step.step_id] = remaining
                blocked = True
                break
            result.sessions.append(ScheduledSession(step.step_id, step.title, placed))
            remaining -= placed.minutes
            earliest_start = placed.end

    return result


def _place_one_session(
    slots: list[TimeBlock],
    sessions_per_day: dict[date, int],
    earliest_start: datetime,
    deadline: datetime,
    rules: SchedulingRules,
    remaining: int,
    minutes_per_day: dict[date, int] | None = None,
) -> TimeBlock | None:
    """Try the normal session length first, then the minimum length, so fragmented days still get used.
    A day's minutes cap (rule 6) may shorten the session to what is left of that day."""
    used = minutes_per_day if minutes_per_day is not None else {}
    shortest = min(rules.min_session_minutes, remaining)
    for wanted in _lengths_to_try(remaining, rules):
        for index, slot in enumerate(slots):
            start = max(slot.start, earliest_start)
            if sessions_per_day.get(start.date(), 0) >= rules.max_sessions_per_day:
                continue
            length = wanted
            cap = (rules.daily_minutes or {}).get(start.weekday())
            if cap is not None:
                length = min(length, cap - used.get(start.date(), 0))
            if rules.weekly_minutes is not None:
                length = min(length, rules.weekly_minutes - _used_that_week(used, start.date()))
            if length < min(shortest, wanted):
                continue
            end = start + timedelta(minutes=length)
            if end > slot.end or end > deadline:
                continue
            booked = TimeBlock(start, end)
            consume_slot(slots, index, booked, rules.break_minutes)
            sessions_per_day[start.date()] = sessions_per_day.get(start.date(), 0) + 1
            used[start.date()] = used.get(start.date(), 0) + length
            return booked
    return None


def usable_minutes(free_slots: list[TimeBlock], rules: SchedulingRules) -> int:
    """The free time the user is willing to use: each day cut to their daily limit (rule 6) and each
    week to their weekly one (rule 8). The honest base for "does it fit?"."""
    per_day: dict[date, int] = {}
    for slot in free_slots:
        per_day[slot.start.date()] = per_day.get(slot.start.date(), 0) + slot.minutes
    per_week: dict[date, int] = {}
    for day, minutes in per_day.items():
        cap = (rules.daily_minutes or {}).get(day.weekday())
        monday = day - timedelta(days=day.weekday())
        per_week[monday] = per_week.get(monday, 0) + (minutes if cap is None else min(minutes, cap))
    if rules.weekly_minutes is None:
        return sum(per_week.values())
    return sum(min(minutes, rules.weekly_minutes) for minutes in per_week.values())


def _used_that_week(used: Mapping[date, int], day: date) -> int:
    monday = day - timedelta(days=day.weekday())
    return sum(used.get(monday + timedelta(days=d), 0) for d in range(7))


def _lengths_to_try(remaining: int, rules: SchedulingRules) -> list[int]:
    first = min(rules.session_minutes, remaining)
    if remaining < rules.min_session_minutes:
        return [max(remaining, SHORTEST_SESSION_MINUTES)]
    lengths = [first]
    if rules.min_session_minutes < first:
        lengths.append(rules.min_session_minutes)
    return lengths


def consume_slot(slots: list[TimeBlock], index: int, booked: TimeBlock, break_minutes: int) -> None:
    """Remove the booked time (plus a short break after it) from the free slot it came from."""
    slot = slots.pop(index)
    pieces: list[TimeBlock] = []
    if booked.start > slot.start:
        pieces.append(TimeBlock(slot.start, booked.start))
    after_break = booked.end + timedelta(minutes=break_minutes)
    if after_break < slot.end:
        pieces.append(TimeBlock(after_break, slot.end))
    for offset, piece in enumerate(pieces):
        slots.insert(index + offset, piece)


def _clip_to_deadline(slot: TimeBlock, deadline: datetime) -> TimeBlock:
    return slot if slot.end <= deadline else TimeBlock(slot.start, deadline)
