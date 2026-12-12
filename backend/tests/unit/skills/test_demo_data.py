"""
test_demo_data.py — The demo's sample plans: three goals (GATE, 5K, Dubai), every step sourced, minutes
from the effort estimator, past sessions done (one missed), future ones planned, same day = same demo.

Called by: pytest
Calls:     skills/demo_data.py
Tested in: this file
"""

from datetime import date
from zoneinfo import ZoneInfo

from app.skills import demo_data
from app.skills.effort_estimator import SkillLevel, estimate_step_minutes

TZ = ZoneInfo("Asia/Kolkata")
TODAY = date(2026, 12, 11)


def test_three_goals_one_per_shape_and_every_step_has_a_source() -> None:
    assert [g.title for g in demo_data.GOALS] == [
        "Crack GATE CSE 2027",
        "Run my first 5K",
        "Dubai trip with family",
    ]
    assert [g.plan_shape for g in demo_data.GOALS] == ["effort", "routine", "itinerary"]
    for goal in demo_data.GOALS:
        for step in goal.steps:
            assert step.source_url.startswith("https://") and step.source_title


def test_minutes_come_from_the_estimator() -> None:
    step = demo_data.GATE.steps[2]
    assert demo_data.step_minutes(step) == estimate_step_minutes(step.size, SkillLevel.INTERMEDIATE)


def test_sessions_past_done_future_planned_and_one_missed() -> None:
    plan = demo_data.sessions(TODAY, TZ)
    assert len(plan) == sum(len(g.steps) for g in demo_data.GOALS) - len(demo_data.trip_days(TODAY))
    for p in plan:
        past = p.starts_at.date() < TODAY
        assert (p.status in {"done", "missed"}) == past
        assert (p.actual_minutes is not None) == (p.status == "done")
        assert 0 < (p.ends_at - p.starts_at).total_seconds() / 60 <= demo_data.SESSION_CAP_MINUTES
    assert [p.status for p in plan].count("missed") == 1
    assert demo_data.sessions(TODAY, TZ) == plan


def test_deadlines_are_after_every_session() -> None:
    plan = demo_data.sessions(TODAY, TZ)
    for g, goal in enumerate(demo_data.GOALS):
        assert all(p.ends_at < demo_data.deadline(goal, TODAY, TZ) for p in plan if p.goal_index == g)


def test_the_three_day_trip_is_three_days_in_a_row_and_due_on_its_last_day() -> None:
    """Production, 12 Dec 2026: the showcase trip had its three days on Dec 16, 19 and 22, due in January."""
    days = [day for _, _, day in demo_data.trip_days(TODAY)]
    assert len(days) == 3 and [(d - days[0]).days for d in days] == [0, 1, 2]
    assert demo_data.deadline(demo_data.DUBAI, TODAY, TZ).date() == days[-1]
    prep = [p for p in demo_data.sessions(TODAY, TZ) if demo_data.GOALS[p.goal_index] is demo_data.DUBAI]
    assert len(prep) == 3 and all(p.ends_at.date() < days[0] for p in prep)


def test_every_goal_has_its_own_area() -> None:
    assert [g.area for g in demo_data.GOALS] == ["learning", "fitness", "travel"]
