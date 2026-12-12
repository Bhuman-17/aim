"""Tests for skills/scheduler.py — one test per rule promised in the module header."""

import random
from datetime import datetime, timedelta
from itertools import pairwise

from app.skills.scheduler import (
    FocusLevel,
    SchedulingRules,
    StepToSchedule,
    rules_for_focus,
    schedule_steps,
)
from app.skills.time_block import TimeBlock

MONDAY = datetime(2026, 12, 7)


def evening(day_offset: int, start_hour: int = 19, end_hour: int = 23) -> TimeBlock:
    day = MONDAY + timedelta(days=day_offset)
    return TimeBlock(day.replace(hour=start_hour), day.replace(hour=end_hour))


def test_sessions_follow_focus_length():
    steps = [StepToSchedule("s1", "Embeddings", 180)]
    result = schedule_steps(
        steps, [evening(0), evening(1)], rules_for_focus(FocusLevel.HIGH), MONDAY + timedelta(days=7)
    )
    assert result.fits
    assert [s.block.minutes for s in result.sessions] == [90, 90]


def test_steps_keep_prerequisite_order():
    steps = [StepToSchedule("a", "First", 120), StepToSchedule("b", "Second", 60)]
    result = schedule_steps(
        steps, [evening(0), evening(1)], SchedulingRules(session_minutes=60), MONDAY + timedelta(days=7)
    )
    last_a = max(s.block.end for s in result.sessions if s.step_id == "a")
    first_b = min(s.block.start for s in result.sessions if s.step_id == "b")
    assert last_a <= first_b


def test_nothing_booked_after_deadline_and_leftover_reported():
    deadline = MONDAY + timedelta(days=1)  # only Monday evening is usable: 4 h
    steps = [StepToSchedule("a", "Big step", 600)]
    result = schedule_steps(
        steps,
        [evening(0), evening(1)],
        SchedulingRules(session_minutes=60, max_sessions_per_day=10),
        deadline,
    )
    assert all(s.block.end <= deadline for s in result.sessions)
    assert not result.fits
    assert result.leftover_minutes == 600 - sum(s.block.minutes for s in result.sessions)


def test_daily_session_cap():
    steps = [StepToSchedule("a", "Step", 300)]
    rules = SchedulingRules(session_minutes=60, max_sessions_per_day=2)
    result = schedule_steps(steps, [evening(d) for d in range(5)], rules, MONDAY + timedelta(days=7))
    per_day: dict = {}
    for s in result.sessions:
        per_day[s.block.start.date()] = per_day.get(s.block.start.date(), 0) + 1
    assert max(per_day.values()) <= 2


def test_short_gaps_get_shorter_sessions():
    gap = TimeBlock(MONDAY.replace(hour=19), MONDAY.replace(hour=19, minute=40))
    steps = [StepToSchedule("a", "Step", 60)]
    result = schedule_steps(
        steps, [gap], SchedulingRules(session_minutes=60, min_session_minutes=30), MONDAY + timedelta(days=1)
    )
    assert [s.block.minutes for s in result.sessions] == [30]
    assert result.unscheduled_minutes == {"a": 30}


def test_property_no_overlaps_and_inside_free_slots():
    """Random calendars: sessions must never overlap and must sit inside a free slot."""
    rng = random.Random(42)
    for _ in range(300):
        slots = []
        for day in range(rng.randint(1, 10)):
            start_hour = rng.randint(6, 20)
            length = rng.randint(30, 240)
            start = (MONDAY + timedelta(days=day)).replace(hour=start_hour)
            slots.append(TimeBlock(start, start + timedelta(minutes=length)))
        steps = [
            StepToSchedule(f"s{i}", f"Step {i}", rng.choice([15, 45, 60, 120, 300]))
            for i in range(rng.randint(1, 6))
        ]
        rules = SchedulingRules(
            session_minutes=rng.choice([30, 60, 90]),
            min_session_minutes=30,
            max_sessions_per_day=rng.randint(1, 4),
            break_minutes=rng.choice([0, 10]),
        )
        result = schedule_steps(steps, slots, rules, MONDAY + timedelta(days=11))

        blocks = sorted(s.block for s in result.sessions)
        for first, second in pairwise(blocks):
            assert not first.overlaps(second)
        for block in blocks:
            assert any(slot.contains(block) for slot in slots)
        booked = sum(b.minutes for b in blocks)
        assert booked + result.leftover_minutes >= result.needed_minutes


def test_rule_7_step_never_booked_after_its_latest_end():
    latest = MONDAY.replace(hour=21)  # only 2 hours of Monday evening are allowed for step "a"
    steps = [StepToSchedule("a", "Book venue", 180, latest_end=latest), StepToSchedule("b", "Invites", 60)]
    result = schedule_steps(
        steps,
        [evening(0), evening(1)],
        SchedulingRules(session_minutes=60, max_sessions_per_day=4, break_minutes=0),
        MONDAY + timedelta(days=3),
    )
    assert all(s.block.end <= latest for s in result.sessions if s.step_id == "a")
    assert result.unscheduled_minutes == {"a": 60, "b": 60}  # order rule: b waits for a


def test_a_daily_minutes_cap_is_never_exceeded_and_a_short_last_session_fills_it():
    # G009 / G010: "only 2 hours a day" — four free hours an evening, but at most 120 minutes booked
    rules = SchedulingRules(
        session_minutes=60, max_sessions_per_day=3, daily_minutes={d: 90 for d in range(7)}
    )
    steps = [StepToSchedule("a", "Polity", 300)]
    result = schedule_steps(steps, [evening(d) for d in range(5)], rules, MONDAY + timedelta(days=7))
    per_day: dict = {}
    for s in result.sessions:
        per_day[s.block.start.date()] = per_day.get(s.block.start.date(), 0) + s.block.minutes
    assert max(per_day.values()) == 90  # 60 + a 30-minute session, never a second full hour
    assert sum(per_day.values()) == 300 and result.fits


def test_a_day_without_a_cap_is_free_to_fill():
    # "3 hours on weekdays" and nothing said about weekends: Saturday (offset 5) is not capped
    caps = {d: 60 for d in range(5)}
    rules = SchedulingRules(session_minutes=60, max_sessions_per_day=3, daily_minutes=caps)
    steps = [StepToSchedule("a", "Mocks", 180)]
    result = schedule_steps(steps, [evening(5)], rules, MONDAY + timedelta(days=7))
    assert sum(s.block.minutes for s in result.sessions) == 180


def test_a_weekly_minutes_cap_is_never_exceeded_and_the_rest_goes_to_the_next_week():
    """Golden G022: "About 15 hours a week"."""
    monday = datetime(2026, 12, 14, 9, 0)
    slots = [TimeBlock(monday + timedelta(days=d), monday + timedelta(days=d, hours=8)) for d in range(14)]
    rules = SchedulingRules(session_minutes=60, max_sessions_per_day=3, weekly_minutes=270)
    result = schedule_steps(
        [StepToSchedule("1", "Build", 500)], slots, rules, deadline=monday + timedelta(days=14)
    )
    weeks: dict[int, int] = {}
    for s in result.sessions:
        week = s.block.start.isocalendar().week
        weeks[week] = weeks.get(week, 0) + s.block.minutes
    assert list(weeks.values()) == [270, 230] and result.fits  # the last session of week 1 is 30 min


def test_usable_time_is_the_free_time_within_the_users_own_limits():
    from app.skills.scheduler import usable_minutes

    slots = [evening(d) for d in range(7)]  # 4 free hours every evening, Monday to Sunday
    assert usable_minutes(slots, SchedulingRules()) == 7 * 240
    assert usable_minutes(slots, SchedulingRules(daily_minutes={d: 120 for d in range(7)})) == 7 * 120
    assert usable_minutes(slots, SchedulingRules(weekly_minutes=600)) == 600
