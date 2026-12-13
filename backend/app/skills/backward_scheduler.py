"""
backward_scheduler.py — Countdown plans: works out a latest-by date for each task, counting back
from a fixed date (wedding day, moving day, visa appointment), then books the work into free time.

Called by: services/plan_service.py (plan shape "countdown")
Calls:     skills/scheduler.py, skills/time_block.py
Tested in: tests/unit/skills/test_backward_scheduler.py

The model only labels each task's lead time ("early", "middle", "late", "final"); the dates come
from the fixed table below, as a share of the time between today and the fixed date, so the same
plan works for a wedding in 3 months or in 12.

Rules it guarantees (each one has a test):
  1. Every latest-by date is before the fixed date and not before the start.
  2. Latest-by dates never go backwards in task order (task 2 can't be due before task 1).
  3. No task's work is booked after its latest-by date (via scheduler rule 7).
  4. "early" tasks are due before "middle", before "late", before "final" (for the same window).
  5. A task's work doesn't start before the tasks of the lead time before it are due ("late" work
     waits for the "middle" due date, "final" for the "late" one), so a final fitting is never booked
     months ahead; "early" and "middle" work may start at once. It always leaves at least a day
     before the task's own due date, so a short countdown still fits.
  6. The latest-by dates are advice, the fixed date is the limit: work that can't be booked by its own date
     although there is free time later is booked later, up to the day before the fixed date.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from app.skills.scheduler import ScheduleResult, SchedulingRules, StepToSchedule, schedule_steps
from app.skills.time_block import TimeBlock


class LeadTime(StrEnum):
    EARLY = "early"  # e.g. book the venue
    MIDDLE = "middle"  # e.g. send invitations
    LATE = "late"  # e.g. final fitting
    FINAL = "final"  # e.g. pack the emergency kit, confirm timings


# Share of the whole window that must still be LEFT when the task is due.
REMAINING_SHARE = {LeadTime.EARLY: 0.6, LeadTime.MIDDLE: 0.3, LeadTime.LATE: 0.1}
FINAL_DAYS_BEFORE = 1  # "final" tasks are due the day before
MIN_DAYS_BEFORE = 1  # nothing is due on the fixed date itself


@dataclass(frozen=True)
class CountdownTask:
    step_id: str
    title: str
    minutes: int
    lead_time: LeadTime


@dataclass
class CountdownResult:
    schedule: ScheduleResult
    latest_by: dict[str, datetime]


def latest_by_dates(tasks: list[CountdownTask], start: datetime, fixed_date: datetime) -> dict[str, datetime]:
    """Latest-by moment for each task, in task order, never going backwards (rules 1, 2, 4)."""
    if fixed_date <= start:
        raise ValueError("The fixed date must be after the start.")
    window = fixed_date - start
    last_allowed = max(start, fixed_date - timedelta(days=MIN_DAYS_BEFORE))
    result: dict[str, datetime] = {}
    previous = start
    for task in tasks:
        if task.lead_time == LeadTime.FINAL:
            due = fixed_date - timedelta(days=FINAL_DAYS_BEFORE)
        else:
            due = fixed_date - window * REMAINING_SHARE[task.lead_time]
        due = min(max(due, start, previous), last_allowed)
        result[task.step_id] = due
        previous = due
    return result


# Rule 5: the lead time whose due date a task's work waits for.
WAITS_FOR = {LeadTime.LATE: LeadTime.MIDDLE, LeadTime.FINAL: LeadTime.LATE}
ROOM_BEFORE_DUE = timedelta(days=1)


def _not_before(lead: LeadTime, start: datetime, fixed_date: datetime, due: datetime) -> datetime | None:
    """Rule 5, but always leaving the task a day before its own due date (a party in 4 days still fits)."""
    before = WAITS_FOR.get(lead)
    if before is None:
        return None
    window = fixed_date - start
    return max(start, min(fixed_date - window * REMAINING_SHARE[before], due - ROOM_BEFORE_DUE))


def plan_countdown(
    tasks: list[CountdownTask],
    free_slots: list[TimeBlock],
    rules: SchedulingRules,
    start: datetime,
    fixed_date: datetime,
) -> CountdownResult:
    """Book each task's work before its latest-by date, in order (rule 3)."""
    latest = latest_by_dates(tasks, start, fixed_date)
    steps = [
        StepToSchedule(
            t.step_id,
            t.title,
            t.minutes,
            latest_end=latest[t.step_id],
            earliest_start=_not_before(t.lead_time, start, fixed_date, latest[t.step_id]),
        )
        for t in tasks
    ]
    schedule = schedule_steps(steps, free_slots, rules, fixed_date)
    if schedule.leftover_minutes:
        # Rule 6: the same order again, up to the day before the fixed date
        relaxed = schedule_steps(
            [StepToSchedule(t.step_id, t.title, t.minutes) for t in tasks], free_slots, rules, fixed_date
        )
        if relaxed.leftover_minutes < schedule.leftover_minutes:
            last = max(start, fixed_date - timedelta(days=MIN_DAYS_BEFORE))
            ends = {s.step_id: s.block.end for s in relaxed.sessions}  # the step's last session
            latest = {k: max(due, last, ends.get(k, due)) for k, due in latest.items()}
            schedule = relaxed
    return CountdownResult(schedule=schedule, latest_by=latest)
