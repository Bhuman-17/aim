"""Tests for skills/backward_scheduler.py — one test per rule in the module header, plus random calendars."""

import random
from datetime import datetime, timedelta

import pytest

from app.skills.backward_scheduler import CountdownTask, LeadTime, latest_by_dates, plan_countdown
from app.skills.scheduler import SchedulingRules
from app.skills.time_block import TimeBlock

START = datetime(2026, 12, 7, 0, 0)
WEDDING = START + timedelta(days=100)


def task(step_id: str, lead: LeadTime, minutes: int = 60) -> CountdownTask:
    return CountdownTask(step_id, step_id, minutes, lead)


def test_rule_1_dates_between_start_and_fixed_date():
    tasks = [task(str(i), lead) for i, lead in enumerate(LeadTime)]
    for due in latest_by_dates(tasks, START, WEDDING).values():
        assert START <= due < WEDDING


def test_rule_2_dates_never_go_backwards_in_order():
    tasks = [task("a", LeadTime.LATE), task("b", LeadTime.EARLY), task("c", LeadTime.MIDDLE)]
    due = latest_by_dates(tasks, START, WEDDING)
    assert due["a"] <= due["b"] <= due["c"]


def test_rule_4_lead_times_in_order():
    tasks = [task(lead.value, lead) for lead in LeadTime]
    due = latest_by_dates(tasks, START, WEDDING)
    assert due["early"] == START + timedelta(days=40)  # 60% of 100 days still left
    assert due["middle"] == START + timedelta(days=70)
    assert due["late"] == START + timedelta(days=90)
    assert due["final"] == WEDDING - timedelta(days=1)


def test_fixed_date_must_be_after_start():
    with pytest.raises(ValueError):
        latest_by_dates([task("a", LeadTime.EARLY)], WEDDING, START)


def test_rule_3_random_calendars_never_book_after_latest_by():
    rng = random.Random(7)
    for _ in range(200):
        days = rng.randint(5, 60)
        fixed = START + timedelta(days=days)
        slots = [
            TimeBlock(
                (START + timedelta(days=d)).replace(hour=18),
                (START + timedelta(days=d)).replace(hour=18)
                + timedelta(minutes=rng.choice([30, 60, 120, 240])),
            )
            for d in range(days)
            if rng.random() < 0.7
        ]
        tasks = [
            task(f"t{i}", rng.choice(list(LeadTime)), rng.choice([30, 60, 120, 300]))
            for i in range(rng.randint(1, 8))
        ]
        result = plan_countdown(tasks, slots, SchedulingRules(session_minutes=60), START, fixed)
        for session in result.schedule.sessions:
            assert session.block.end <= result.latest_by[session.step_id]
            assert any(slot.contains(session.block) for slot in slots)
        placed = {t.step_id: 0 for t in tasks}
        for session in result.schedule.sessions:
            placed[session.step_id] += session.block.minutes
        for t in tasks:
            assert placed[t.step_id] + result.schedule.unscheduled_minutes.get(t.step_id, 0) >= t.minutes


def test_rule_5_late_and_final_work_waits_for_its_part_of_the_countdown():
    # R10: a wedding 14 Feb: "final measurements" was booked six times in the first week of December
    evenings = [
        TimeBlock(START + timedelta(days=d, hours=19), START + timedelta(days=d, hours=22))
        for d in range(100)
    ]
    tasks = [
        task("venue", LeadTime.EARLY, 120),
        task("invites", LeadTime.MIDDLE, 60),
        task("fitting", LeadTime.LATE, 60),
        task("confirm", LeadTime.FINAL, 30),
    ]
    result = plan_countdown(tasks, evenings, SchedulingRules(session_minutes=60), START, WEDDING)
    assert result.schedule.fits
    first = {s.step_id: s.block.start for s in reversed(result.schedule.sessions)}
    assert first["venue"] < START + timedelta(days=2)  # early work still starts at once
    assert first["fitting"] >= result.latest_by["invites"]  # not before the middle tasks are due
    assert first["confirm"] >= result.latest_by["fitting"]


def test_rule_5_never_makes_a_short_countdown_impossible():
    # G034: a kid's party in 4 days; final tasks are due the day before, so they can't wait 3.6 days
    party = START + timedelta(days=4)
    evenings = [
        TimeBlock(START + timedelta(days=d, hours=17), START + timedelta(days=d, hours=22)) for d in range(4)
    ]
    tasks = [task("cake", LeadTime.EARLY), task("games", LeadTime.LATE), task("balloons", LeadTime.FINAL)]
    result = plan_countdown(tasks, evenings, SchedulingRules(session_minutes=60), START, party)
    assert result.schedule.fits
    for s in result.schedule.sessions:
        assert s.block.end <= result.latest_by[s.step_id]


def test_rule_6_a_missed_latest_by_date_is_booked_later_when_there_is_time_before_the_fixed_date():
    """Production, 12 Dec 2026: "1 h won't get booked" with 51 h free: the task's own window was busy."""
    start = datetime(2026, 12, 12, 8)
    fixed = start + timedelta(days=20)
    late = start + timedelta(days=15)  # the only free time comes after the early task's latest-by date
    free = [TimeBlock(late, late + timedelta(hours=6))]
    result = plan_countdown([task("a", LeadTime.EARLY)], free, SchedulingRules(), start, fixed)
    assert result.schedule.leftover_minutes == 0
    assert all(s.block.end <= result.latest_by["a"] <= fixed for s in result.schedule.sessions)
