"""
test_budget.py — The user's budget is parsed exactly and split so the lines add up to the total.

Called by: pytest
Calls:     app/skills/budget.py
Tested in: (this file)
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.skills.budget import is_per_night, parse_inr, split, stated_budget, with_answered_budget


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("₹3 lakh", 300_000),
        ("around Rs 2.5 lakh", 250_000),
        ("15k each", 15_000),
        ("2,50,000", 250_000),
        ("1 crore", 10_000_000),
        (300000, 300_000),
        ("no idea", None),
        (None, None),
    ],
)
def test_parse_inr(text: object, amount: int | None) -> None:
    assert parse_inr(text) == amount  # type: ignore[arg-type]


def test_stated_budget_detects_per_person() -> None:
    assert stated_budget({"budget_inr_per_person": "15000"}) == (15_000, True)
    assert stated_budget({"budget": "15k each"}) == (15_000, True)
    assert stated_budget({"budget_inr": 300000}) == (300_000, False)
    assert stated_budget({"destination": "Goa"}) is None


def test_split_uses_the_playbook_table() -> None:
    budget = split(300_000, {"Travel": 35, "Stay": 30, "Food": 15, "Fun": 12, "Buffer": 8})
    assert budget is not None
    assert [line.amount_inr for line in budget.lines] == [105_000, 90_000, 45_000, 36_000, 24_000]


def test_split_refuses_a_table_that_does_not_add_up() -> None:
    assert split(1000, {"A": 50, "B": 40}) is None
    assert split(0, {"A": 100}) is None


@given(st.integers(min_value=1, max_value=10**9), st.lists(st.integers(1, 40), min_size=1, max_size=6))
def test_lines_always_add_up(total: int, raw: list[int]) -> None:
    shares = {f"L{i}": p for i, p in enumerate(raw)}
    shares[f"L{len(raw)}"] = 0
    remainder = 100 - sum(raw)
    if remainder < 0:
        return
    shares[f"L{len(raw)}"] = remainder
    budget = split(total, shares)
    assert budget is not None
    assert sum(line.amount_inr for line in budget.lines) == total
    assert all(line.amount_inr >= 0 for line in budget.lines)


def test_a_range_shares_its_unit():
    # "Budget 10-20k in total" (golden G052) is 10,000 to 20,000, not 10 rupees
    from app.skills.budget import inr_range

    assert parse_inr("10-20k total") == 10_000
    assert inr_range("10-20k total") == (10_000, 20_000)
    assert inr_range("₹1 to 2 lakh") == (100_000, 200_000)
    assert inr_range("5000 total") == (5_000, 5_000)
    assert inr_range("no idea") is None


def test_a_budget_given_in_an_answer_is_used():
    """Production, 12 Dec 2026: a budget typed into an optional answer was ignored."""
    facts = {"destination": "Bangalore"}
    asked = with_answered_budget(facts, {"budget_per_night_inr": "₹3-7k a night"})
    assert asked["budget_per_night_inr"] == "₹3-7k a night" and is_per_night(asked)
    typed = with_answered_budget(facts, {"q1_x_food": "Breakfast, and keep it under 8k a night"})
    assert stated_budget(typed) == (8000, False) and is_per_night(typed)
    total = with_answered_budget({"budget_inr": "5000"}, {"q1_x_stay": "rs 20000 total"})
    assert stated_budget(total) == (20000, False) and not is_per_night(total)
    for plain in ("2 guests", "5 km away", "Wi-Fi, Pool", "not sure", "room 12"):
        assert with_answered_budget(facts, {"q1_other": plain}) == facts
