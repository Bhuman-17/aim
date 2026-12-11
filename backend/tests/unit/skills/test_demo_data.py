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
    assert len(plan) == sum(len(g.steps) for g in demo_data.GOALS)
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
