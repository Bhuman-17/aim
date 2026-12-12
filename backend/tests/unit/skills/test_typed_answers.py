"""
test_typed_answers.py — Typed answers to the fixed questions: lengths, times from now, weekends, counts.

Tests: app/skills/typed_answers.py
"""

from __future__ import annotations

from datetime import date

import pytest

from app.skills.plan_inputs import Shape, parse_plan_inputs
from app.skills.typed_answers import duration, settle, weekend, weekend_plan

TODAY = date(2026, 12, 12)  # a Saturday


@pytest.mark.parametrize(
    ("typed", "weeks"),
    [
        ("In 1 month", "4"),
        ("1 month", "4"),
        ("for a week", "1"),
        ("2 din", "1"),
        ("ek mahina", "4"),
        ("do hafte", "2"),
        ("3 mahine ke liye", "13"),
        ("about 6 weeks", "6"),
        ("2 months", "9"),
        ("half a year", "26"),
        ("a year", "52"),
        ("5 years", "52"),
        ("next month", "4"),
        ("till 9 Jan", "4"),
        ("10", "10"),
        ("8", "8"),
        ("you decide", "4"),
    ],
)
def test_how_long_is_read_as_weeks(typed: str, weeks: str) -> None:
    assert settle("weeks", typed, TODAY) == weeks


@pytest.mark.parametrize(
    ("typed", "day"),
    [
        ("in 1 month", "2027-01-12"),
        ("for a week", "2026-12-19"),
        ("2 din", "2026-12-14"),
        ("25 Dec", "2026-12-25"),
        ("March 3rd", "2027-03-03"),
        ("25/12", "2026-12-25"),
        ("kal", "2026-12-13"),
        ("Friday", "2026-12-18"),
        ("this weekend", "2026-12-12"),
        ("next month", "2027-01-12"),
        ("2027-02-07", "2027-02-07"),
    ],
)
def test_a_typed_date_is_read(typed: str, day: str) -> None:
    assert settle("fixed_date", typed, TODAY) == day
    assert settle("deadline", typed, TODAY) == day


@pytest.mark.parametrize("typed", ["dunno", "2020-01-01", "in 5 years", "30 February 2027"])
def test_a_date_that_cannot_be_used_is_asked_again_not_guessed(typed: str) -> None:
    assert settle("fixed_date", typed, TODAY) is None


@pytest.mark.parametrize(
    ("typed", "count"),
    [("3", "3"), ("thrice", "3"), ("twice a week", "2"), ("roz", "7"), ("every day", "7"), ("maybe", "3")],
)
def test_how_often(typed: str, count: str) -> None:
    assert settle("sessions_per_week", typed, TODAY) == count


def test_level_and_other_answers() -> None:
    assert settle("level", "never done it", TODAY) == "beginner"
    assert settle("level", "hmm", TODAY) == "intermediate"
    assert settle("q1_party", "2 friends", TODAY) == "2 friends"


def test_every_settled_answer_is_accepted_by_the_planner() -> None:
    typed = {"level": "??", "sessions_per_week": "99 times", "weeks": "900 weeks"}
    settled = {k: settle(k, v, TODAY) or "" for k, v in typed.items()}
    inputs = parse_plan_inputs(Shape.ROUTINE, settled, TODAY)
    assert (inputs.sessions_per_week, inputs.weeks) == (7, 52)


def test_sessions_in_a_week_are_not_a_length() -> None:
    assert duration("3 days a week") is None
    assert duration("hafte me 3 din") is None
    assert duration("3 days a week for 2 months") == (2, "month")
    assert duration("2 din") == (2, "day")


@pytest.mark.parametrize(
    ("today", "text", "days"),
    [
        (date(2026, 12, 9), "plan my weekend", (12, 13)),  # Wednesday
        (date(2026, 12, 12), "plan my weekend", (12, 13)),  # Saturday: today counts
        (date(2026, 12, 13), "this weekend", (13, 13)),  # Sunday
        (date(2026, 12, 9), "next weekend", (19, 20)),
        (date(2026, 12, 9), "iss weekend kuch plan karo", (12, 13)),
    ],
)
def test_the_weekend_is_the_coming_saturday_and_sunday(today: date, text: str, days: tuple[int, int]) -> None:
    assert weekend(text, today) == (date(2026, 12, days[0]), date(2026, 12, days[1]))


@pytest.mark.parametrize(
    "text",
    ["gym every weekend", "study on weekends", "a weekend in January", "weekend sessions only", "my week"],
)
def test_other_weekends_are_not_a_date(text: str) -> None:
    assert weekend(text, TODAY) is None


@pytest.mark.parametrize(
    ("text", "is_one"),
    [
        ("ok then plan my weekend", True),
        ("plan something fun for the weekend", True),
        ("weekend ka plan banao", True),
        ("plan a weekend trip to Goa", False),
        ("plan my study schedule, I'm busy this weekend", False),
        ("finish my report this weekend", False),
    ],
)
def test_a_goal_that_is_the_weekend_itself(text: str, is_one: bool) -> None:
    assert (weekend_plan(text, TODAY) is not None) is is_one
