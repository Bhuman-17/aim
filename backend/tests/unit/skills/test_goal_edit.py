"""
test_goal_edit.py — Editing a booked plan: order, rename, add, remove (never a step with done work),
remaining minutes, hours per day, budget rescaling and the plain-English change list.

Called by: pytest.  Calls: app/skills/goal_edit.py.  Tested in: this file.
"""

from __future__ import annotations

import itertools
from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.skills.goal_edit import (
    EditError,
    StepState,
    StepWanted,
    apply_step_edits,
    change_lines,
    check_deadline,
    inr,
    remaining_minutes,
    rescale_budget,
    rules_for_hours,
)
from app.skills.scheduler import FocusLevel

STEPS = [
    StepState("a", "Book flights", 1, 60),
    StepState("b", "Apply for visa", 2, 120, done_minutes=30),
    StepState("c", "Plan days", 3, 90),
]


def ids():
    counter = itertools.count(1)
    return lambda: f"new-{next(counter)}"


def test_reorder_rename_add_and_remove():
    wanted = [
        StepWanted("Apply for UAE visa", id="b"),
        StepWanted("Book flights", id="a"),
        StepWanted("Desert safari", est_minutes=60),
    ]
    plan = apply_step_edits(STEPS, wanted, ids())
    assert [(s.id, s.position, s.title) for s in plan.steps] == [
        ("b", 1, "Apply for UAE visa"),
        ("a", 2, "Book flights"),
        ("new-1", 3, "Desert safari"),
    ]
    assert [s.id for s in plan.removed] == ["c"] and plan.added_ids == ["new-1"]
    lines = change_lines({"steps": STEPS}, {}, plan, None)
    assert "Renamed 'Apply for visa' to 'Apply for UAE visa'." in lines
    assert "Added 'Desert safari'." in lines and "Removed 'Plan days'." in lines
    assert "Changed the order of the steps." in lines


def test_a_step_with_done_work_cannot_be_removed():
    with pytest.raises(EditError, match="has work done"):
        apply_step_edits(STEPS, [StepWanted("Book flights", id="a")], ids())


@pytest.mark.parametrize(
    "wanted",
    [
        [],
        [StepWanted("   ", id="a"), StepWanted("x", id="b"), StepWanted("y", id="c")],
        [StepWanted("New", est_minutes=5), StepWanted("x", id="b")],
        [StepWanted("x", id="zzz"), StepWanted("x", id="b")],
        [StepWanted("x", id="b"), StepWanted("x", id="b")],
    ],
)
def test_bad_edits_are_refused(wanted):
    with pytest.raises(EditError):
        apply_step_edits(STEPS, wanted, ids())


def test_time_never_drops_below_the_work_done():
    plan = apply_step_edits(STEPS, [StepWanted(s.title, id=s.id, est_minutes=15) for s in STEPS], ids())
    visa = next(s for s in plan.steps if s.id == "b")
    assert visa.est_minutes == 30 and remaining_minutes(visa) == 0


def test_hours_per_day_become_sessions():
    rules = rules_for_hours(FocusLevel.MEDIUM, 2)
    assert (rules.session_minutes, rules.max_sessions_per_day) == (60, 2)
    half = rules_for_hours(FocusLevel.HIGH, 0.5)
    assert (half.session_minutes, half.max_sessions_per_day) == (30, 1)


@given(st.integers(min_value=0, max_value=10**9))
def test_budget_parts_always_add_up(total):
    budget = {
        "total_inr": 100,
        "per_person": False,
        "lines": [
            {"label": "Flights", "percent": 33, "amount_inr": 33},
            {"label": "Stay", "percent": 33, "amount_inr": 33},
            {"label": "Food", "percent": 34, "amount_inr": 34},
        ],
    }
    out = rescale_budget(budget, total)
    assert sum(line["amount_inr"] for line in out["lines"]) == total
    assert [line["percent"] for line in out["lines"]] == [33, 33, 34]


def test_deadline_must_be_in_the_future_and_money_reads_well():
    with pytest.raises(EditError):
        check_deadline(date(2026, 12, 10), date(2026, 12, 10))
    check_deadline(date(2026, 12, 11), date(2026, 12, 10))
    assert inr(250000) == "₹2,50,000" and inr(999) == "₹999" and inr(12345678) == "₹1,23,45,678"
    lines = change_lines(
        {"title": "Trip", "deadline": date(2027, 2, 14), "budget": {"total_inr": 250000}},
        {"title": "Dubai trip", "deadline": date(2027, 2, 28), "budget": {"total_inr": 200000}},
        None,
        2,
    )
    assert lines == [
        "Renamed the goal to 'Dubai trip'.",
        "Deadline 14 Feb 2027 → 28 Feb 2027.",
        "About 2 h a day for this goal.",
        "Budget ₹2,50,000 → ₹2,00,000.",
    ]
