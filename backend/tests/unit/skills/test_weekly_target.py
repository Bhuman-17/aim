"""
test_weekly_target.py — The weekly target, progress line and comparison of a "file fact + progress" reply.

Called by: pytest
Calls:     skills/weekly_target.py
Tested in: this file.
"""

import re

from hypothesis import given
from hypothesis import strategies as st

from app.skills.weekly_target import WeeklyTarget, compare, percent, progress_line, weekly_target


def test_the_guide_sentence_gives_four_times_a_week():
    fact = (
        "Your guide says to run 4 times per week in the normal weeks, with week 4 and week 8 dropping "
        "to 3 runs."
    )
    assert weekly_target(fact) == WeeklyTarget(4, "times")


def test_other_wordings():
    assert weekly_target("Plan 3 sessions each week.") == WeeklyTarget(3, "sessions")
    assert weekly_target("Aim for 5 workouts weekly") == WeeklyTarget(5, "workouts")
    assert weekly_target("Do 1 runs a week") == WeeklyTarget(1, "run")
    assert weekly_target("Week 4 is lighter, rest 90 s between repeats.") is None
    assert weekly_target("Run 40 times per week") is None  # not a session target


def test_progress_line_numbers_come_from_the_counts():
    assert progress_line("fitness", 8, 5) == "This week: 5 of 8 fitness sessions done (63%)."
    assert progress_line("fitness", 0, 0) == "You have no fitness sessions planned this week yet."
    assert progress_line("", 3, 3) == "This week: 3 of 3 sessions done (100%)."


def test_compare_with_the_target():
    four = WeeklyTarget(4, "times")
    assert compare(four, 8, 5) == "That meets your guide's 4 times a week."
    assert compare(four, 8, 1) == "Your guide says 4 times a week, so 3 more to go this week."
    assert compare(four, 2, 1) == "Your guide says 4 times a week, but only 2 are booked this week."
    assert compare(four, 1, 0) == "Your guide says 4 times a week, but only 1 is booked this week."
    assert compare(four, 0, 0) == "Your guide says 4 times a week: none are booked yet."
    assert compare(None, 8, 5) == ""


@given(st.integers(0, 50), st.integers(0, 50), st.integers(1, 21))
def test_every_number_in_the_reply_is_an_input_or_derived_by_code(planned, done, count):
    done = min(done, planned)
    text = progress_line("fitness", planned, done) + " " + compare(WeeklyTarget(count, "runs"), planned, done)
    allowed = {planned, done, count, count - done, percent(done, planned)}
    numbers = {int(n) for n in re.findall(r"\d+", text)}
    assert numbers <= allowed
    assert "can't tell" not in text
