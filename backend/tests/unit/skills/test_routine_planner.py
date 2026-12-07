"""Tests for skills/routine_planner.py — one test per rule in the module header, plus random calendars."""

import random
from datetime import datetime, timedelta

from app.skills.effort_estimator import SkillLevel
from app.skills.routine_planner import (
    FIRST_WEEK_MINUTES,
    MAX_GROWTH,
    place_routine,
    progression,
    week_minutes,
)
from app.skills.time_block import TimeBlock

START = datetime(2026, 12, 7, 0, 0)  # a Monday


def evenings(days: int, minutes: int = 120) -> list[TimeBlock]:
    return [
        TimeBlock(
            (START + timedelta(days=d)).replace(hour=19),
            (START + timedelta(days=d)).replace(hour=19) + timedelta(minutes=minutes),
        )
        for d in range(days)
    ]


def test_rule_1_sessions_per_week():
    sessions = progression(SkillLevel.BEGINNER, weeks=8, sessions_per_week=3)
    assert len(sessions) == 24
    assert all(sum(1 for s in sessions if s.week == w) == 3 for w in range(1, 9))


def test_rule_2_grows_gently_with_easy_weeks_and_a_cap():
    for level in SkillLevel:
        cap = FIRST_WEEK_MINUTES[level] * MAX_GROWTH
        last_normal = 0
        for week in range(1, 25):
            minutes, easy = week_minutes(level, week)
            assert minutes <= cap
            if easy:
                assert minutes < last_normal  # an easier week really is easier
            else:
                assert minutes >= last_normal  # otherwise it never drops
                last_normal = minutes
        assert week_minutes(level, 4)[1] and not week_minutes(level, 5)[1]
    assert week_minutes(SkillLevel.BEGINNER, 1) == (20, False)


def test_rule_3_spread_over_different_days_inside_free_time():
    sessions = progression(SkillLevel.INTERMEDIATE, weeks=2, sessions_per_week=3)
    result = place_routine(sessions, evenings(14), START)
    assert result.fits
    days = [p.block.start.date() for p in result.placed]
    assert len(days) == len(set(days))
    week_one = sorted(p.block.start.day for p in result.placed if p.session.week == 1)
    assert week_one == [7, 9, 11]  # Monday, Wednesday, Friday


def test_rule_4_unplaceable_sessions_are_reported():
    sessions = progression(SkillLevel.ADVANCED, weeks=1, sessions_per_week=5)
    result = place_routine(sessions, evenings(7, minutes=30)[:2], START)  # two short evenings only
    assert not result.fits
    assert len(result.unplaced) == 5  # 45-minute sessions don't fit in 30 minutes
    assert result.leftover_minutes == 5 * 45


def test_random_calendars_respect_rules():
    rng = random.Random(11)
    for _ in range(200):
        weeks, per_week = rng.randint(1, 6), rng.randint(1, 6)
        slots = [s for s in evenings(7 * weeks, rng.choice([20, 45, 90])) if rng.random() < 0.8]
        result = place_routine(progression(rng.choice(list(SkillLevel)), weeks, per_week), slots, START)
        assert len(result.placed) + len(result.unplaced) == weeks * per_week
        days = [p.block.start.date() for p in result.placed]
        assert len(days) == len(set(days))
        for p in result.placed:
            assert any(slot.contains(p.block) for slot in slots)
            week_start = START + timedelta(days=7 * (p.session.week - 1))
            assert week_start <= p.block.start and p.block.end <= week_start + timedelta(days=7)
