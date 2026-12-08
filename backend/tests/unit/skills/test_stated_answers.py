"""
skills/stated_answers.py: values the user already said become answers only when they are usable.
"""

from datetime import date

from app.skills.plan_inputs import Shape
from app.skills.stated_answers import prefill

TODAY = date(2026, 12, 9)


def test_a_future_date_answers_both_date_questions():
    out = prefill(Shape.ITINERARY, {"date": "2026-12-25", "end_date": "2026-12-31"}, TODAY)
    assert out.answers == {"deadline": "2026-12-25", "fixed_date": "2026-12-25", "end_date": "2026-12-31"}
    assert out.questions == []


def test_a_past_date_is_asked_about_with_next_year_suggested():
    out = prefill(Shape.ITINERARY, {"date": "2026-12-05"}, TODAY)
    assert "fixed_date" not in out.answers
    (question,) = out.questions
    assert question.id == "fixed_date" and "has already passed" in question.text
    assert question.options[0].value == "2027-12-05"
    assert prefill(Shape.EFFORT, {"date": "2026-12-09"}, TODAY).questions[0].id == "deadline"  # today too


def test_impossible_values_are_ignored():
    out = prefill(
        Shape.ROUTINE, {"date": "2031-01-01", "level": "guru", "sessions_per_week": 9, "weeks": 0}, TODAY
    )
    assert out.answers == {} and out.questions == []
    backwards = prefill(Shape.ITINERARY, {"date": "2027-01-20", "end_date": "2027-01-10"}, TODAY)
    assert backwards.answers == {}


def test_level_and_routine_numbers_and_playbook_default():
    out = prefill(Shape.ROUTINE, {"level": "Beginner", "sessions_per_week": 7, "weeks": 4}, TODAY)
    assert out.answers == {"level": "beginner", "sessions_per_week": "7", "weeks": "4"}
    assert prefill(Shape.ROUTINE, {}, TODAY, skip={"level"}).answers == {"level": "intermediate"}
    assert prefill(Shape.ROUTINE, {"sessions_per_week": True}, TODAY).answers == {}  # a bool is not a number
