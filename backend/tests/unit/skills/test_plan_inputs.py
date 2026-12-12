"""Tests for skills/plan_inputs.py: fixed questions per shape and parsing the user's answers."""

from datetime import date

import pytest

from app.skills.effort_estimator import SkillLevel
from app.skills.plan_inputs import (
    InvalidAnswerError,
    MissingAnswersError,
    QuestionKind,
    Shape,
    parse_plan_inputs,
    required_questions,
    scheduling_shape,
)

TODAY = date(2026, 12, 3)


def test_each_shape_asks_its_fixed_questions():
    assert [q.id for q in required_questions(Shape.EFFORT, TODAY)] == ["deadline", "level"]
    assert [q.id for q in required_questions(Shape.COUNTDOWN, TODAY)] == ["fixed_date"]
    assert [q.id for q in required_questions(Shape.ROUTINE, TODAY)] == ["level", "sessions_per_week", "weeks"]


def test_answered_questions_are_skipped():
    assert [q.id for q in required_questions(Shape.EFFORT, TODAY, {"level"})] == ["deadline"]


def test_date_questions_suggest_real_dates_after_today():
    question = required_questions(Shape.COUNTDOWN, TODAY)[0]
    assert question.kind == QuestionKind.DATE
    assert [o.value for o in question.options] == ["2026-12-17", "2027-01-02", "2027-03-04", "2027-06-03"]
    assert all(2 <= len(q.options) <= 4 for s in Shape for q in required_questions(s, TODAY))


def test_parse_effort():
    inputs = parse_plan_inputs(Shape.EFFORT, {"deadline": "2027-01-15", "level": "beginner"}, TODAY)
    assert inputs.deadline == date(2027, 1, 15)
    assert inputs.level == SkillLevel.BEGINNER


def test_parse_routine():
    inputs = parse_plan_inputs(
        Shape.ROUTINE, {"level": "intermediate", "sessions_per_week": "3", "weeks": "8"}, TODAY
    )
    assert (inputs.sessions_per_week, inputs.weeks) == (3, 8)


def test_countdown_without_a_fixed_date_is_rejected():
    with pytest.raises(MissingAnswersError) as error:
        parse_plan_inputs(Shape.COUNTDOWN, {"level": "beginner"}, TODAY)
    assert error.value.question_ids == ["fixed_date"]


@pytest.mark.parametrize(
    ("answers", "bad"),
    [
        ({"deadline": "2026-12-01", "level": "beginner"}, "deadline"),  # in the past
        ({"deadline": "2029-01-01", "level": "beginner"}, "deadline"),  # more than two years
        ({"deadline": "next friday", "level": "beginner"}, "deadline"),  # not a date
        ({"deadline": "2027-01-15", "level": "guru"}, "level"),
    ],
)
def test_invalid_answers_say_which_question(answers, bad):
    with pytest.raises(InvalidAnswerError) as error:
        parse_plan_inputs(Shape.EFFORT, answers, TODAY)
    assert error.value.question_id == bad


def test_routine_numbers_are_bounded():
    with pytest.raises(InvalidAnswerError):
        parse_plan_inputs(Shape.ROUTINE, {"level": "beginner", "sessions_per_week": "9", "weeks": "8"}, TODAY)


def test_itinerary_is_scheduled_as_a_countdown_until_day_6():
    assert scheduling_shape(Shape.ITINERARY) == Shape.COUNTDOWN
    assert scheduling_shape(Shape.ROUTINE) == Shape.ROUTINE


def test_a_deadline_answers_a_countdown_date_too():
    assert required_questions(Shape.COUNTDOWN, TODAY, {"deadline"}) == []
    inputs = parse_plan_inputs(Shape.COUNTDOWN, {"deadline": "2027-02-14"}, TODAY)
    assert inputs.fixed_date == date(2027, 2, 14)


def test_today_is_a_valid_deadline_and_yesterday_is_not():
    # "by tonight" (golden G056) is accepted; the clarifier only lets today through when it was said
    assert (
        parse_plan_inputs(Shape.EFFORT, {"deadline": "2026-12-03", "level": "beginner"}, TODAY).deadline
        == TODAY
    )
    with pytest.raises(InvalidAnswerError):
        parse_plan_inputs(Shape.EFFORT, {"deadline": "2026-12-02", "level": "beginner"}, TODAY)


@pytest.mark.parametrize(
    ("typed", "level"),
    [
        ("Some experience", "intermediate"),  # the option's label typed or sent instead of its value
        ("New to this", "beginner"),
        ("confident", "advanced"),
        ("complete beginner", "beginner"),
        ("I've done it before", "intermediate"),
    ],
)
def test_a_level_typed_in_words_is_understood(typed, level):
    inputs = parse_plan_inputs(Shape.EFFORT, {"deadline": "2027-01-15", "level": typed}, TODAY)
    assert inputs.level == level


def test_a_level_that_means_nothing_is_still_asked_again():
    with pytest.raises(InvalidAnswerError):
        parse_plan_inputs(Shape.EFFORT, {"deadline": "2027-01-15", "level": "purple"}, TODAY)
