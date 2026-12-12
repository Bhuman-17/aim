"""
plan_inputs.py — The fixed questions every plan shape needs, and checking the user's answers to them.

Called by: agents/clarifier_agent.py (adds these questions to the model's own), agents/graph.py
           (the "check inputs" step), services/plan_service.py (turns answers into dates and numbers)
Calls:     nothing (pure functions)
Tested in: tests/unit/skills/test_plan_inputs.py

Why this exists: dates and numbers must never come from the model. So every number a plan depends
on (deadline, event date, level, sessions per week, number of weeks) is asked with a FIXED question
from this file, answered by the user with a tap (or a date picker), and parsed here.
The model may add context questions ("Which subjects?"), but it never supplies these values.

Shape rules (also tested):
  * effort     needs a deadline and the user's level.
  * countdown  needs the fixed date (wedding day, moving day...).
  * routine    needs the level, sessions per week and how many weeks.
  * itinerary  is not built until Day 6; for now it is planned as a countdown to the start date.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum

from app.skills.effort_estimator import SkillLevel


class Shape(StrEnum):
    EFFORT = "effort"
    COUNTDOWN = "countdown"
    ROUTINE = "routine"
    ITINERARY = "itinerary"


class QuestionKind(StrEnum):
    CHOICE = "choice"  # tap one option (the user may also type an answer)
    DATE = "date"  # tap a suggested date or pick one


@dataclass(frozen=True)
class Option:
    label: str
    value: str


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    kind: QuestionKind
    options: list[Option] = field(default_factory=list)
    allow_free_text: bool = True


MAX_DAYS_AHEAD = 730  # plans reach at most two years ahead
SESSIONS_PER_WEEK_CHOICES = (2, 3, 4, 5)
WEEKS_CHOICES = (4, 8, 12)
MAX_SESSIONS_PER_WEEK = 7
MAX_WEEKS = 52

# Suggested dates for date questions: label -> days from today.
DATE_SUGGESTIONS = (("In 2 weeks", 14), ("In 1 month", 30), ("In 3 months", 91), ("In 6 months", 182))

LEVEL_OPTIONS = [
    Option("New to this", SkillLevel.BEGINNER),
    Option("Some experience", SkillLevel.INTERMEDIATE),
    Option("Confident", SkillLevel.ADVANCED),
]


class MissingAnswersError(ValueError):
    """Some required answers are missing; `question_ids` says which ones to ask."""

    def __init__(self, question_ids: list[str]) -> None:
        super().__init__(f"Missing answers: {', '.join(question_ids)}")
        self.question_ids = question_ids


class InvalidAnswerError(ValueError):
    def __init__(self, question_id: str, message: str) -> None:
        super().__init__(message)
        self.question_id = question_id


@dataclass(frozen=True)
class PlanInputs:
    """Everything numeric a plan needs, all from the user's own answers."""

    shape: Shape
    level: SkillLevel = SkillLevel.INTERMEDIATE
    deadline: date | None = None  # effort: work must be done before this day starts
    fixed_date: date | None = None  # countdown: the day everything is for
    sessions_per_week: int | None = None  # routine
    weeks: int | None = None  # routine


REQUIRED_BY_SHAPE: dict[Shape, tuple[str, ...]] = {
    Shape.EFFORT: ("deadline", "level"),
    Shape.COUNTDOWN: ("fixed_date",),
    Shape.ROUTINE: ("level", "sessions_per_week", "weeks"),
    Shape.ITINERARY: ("fixed_date",),
}


# A deadline and a countdown's fixed date are the same answer ("the date"); if the plan shape changes
# between effort and countdown, the user is not asked for it twice.
DATE_ALIASES = {"deadline": "fixed_date", "fixed_date": "deadline"}


def with_date_aliases(answers: dict[str, str]) -> dict[str, str]:
    filled = dict(answers)
    for qid, other in DATE_ALIASES.items():
        if not filled.get(qid, "").strip() and filled.get(other, "").strip():
            filled[qid] = filled[other]
    return filled


def scheduling_shape(shape: Shape) -> Shape:
    """The shape AIm can actually schedule today (itinerary arrives on Day 6)."""
    return Shape.COUNTDOWN if shape == Shape.ITINERARY else shape


def date_options(today: date) -> list[Option]:
    return [Option(label, (today + timedelta(days=days)).isoformat()) for label, days in DATE_SUGGESTIONS]


def fixed_question(question_id: str, shape: Shape, today: date) -> Question:
    """The fixed wording and options for one required question."""
    if question_id == "deadline":
        return Question("deadline", "When is your deadline?", QuestionKind.DATE, date_options(today))
    if question_id == "fixed_date":
        text = (
            "When does it start?" if shape == Shape.ITINERARY else "What's the date you're working towards?"
        )
        return Question("fixed_date", text, QuestionKind.DATE, date_options(today))
    if question_id == "level":
        return Question(
            "level", "How much experience do you have with this?", QuestionKind.CHOICE, LEVEL_OPTIONS
        )
    if question_id == "sessions_per_week":
        options = [Option(f"{n} times a week", str(n)) for n in SESSIONS_PER_WEEK_CHOICES]
        return Question("sessions_per_week", "How often can you do it?", QuestionKind.CHOICE, options)
    if question_id == "weeks":
        options = [Option(f"{n} weeks", str(n)) for n in WEEKS_CHOICES]
        return Question("weeks", "For how long, to start with?", QuestionKind.CHOICE, options)
    raise KeyError(question_id)


def required_questions(shape: Shape, today: date, answered: set[str] | None = None) -> list[Question]:
    """The fixed questions this shape still needs (skipping those already answered)."""
    answered = set(answered or set())
    answered |= {DATE_ALIASES[q] for q in answered if q in DATE_ALIASES}
    return [fixed_question(qid, shape, today) for qid in REQUIRED_BY_SHAPE[shape] if qid not in answered]


def parse_plan_inputs(shape: Shape, answers: dict[str, str], today: date) -> PlanInputs:
    """Check the answers fit the shape and turn them into typed values. Raises on missing/invalid."""
    answers = with_date_aliases(answers)
    missing = [qid for qid in REQUIRED_BY_SHAPE[shape] if not answers.get(qid, "").strip()]
    if missing:
        raise MissingAnswersError(missing)
    values: dict[str, object] = {}
    if "level" in answers and answers["level"].strip():
        values["level"] = _parse_level(answers["level"])
    for qid in ("deadline", "fixed_date"):
        if qid in REQUIRED_BY_SHAPE[shape]:
            values[qid] = _parse_future_date(qid, answers[qid], today)
    if shape == Shape.ROUTINE:
        values["sessions_per_week"] = _parse_int(
            "sessions_per_week", answers["sessions_per_week"], 1, MAX_SESSIONS_PER_WEEK
        )
        values["weeks"] = _parse_int("weeks", answers["weeks"], 1, MAX_WEEKS)
    return PlanInputs(shape=shape, **values)  # type: ignore[arg-type]


# A level typed in words, or an option's label sent instead of its value (checked in this order).
LEVEL_WORDS: tuple[tuple[SkillLevel, re.Pattern[str]], ...] = (
    (
        SkillLevel.BEGINNER,
        re.compile(r"\b(new|beginner|never|scratch|first time|no experience|none)\b", re.I),
    ),
    (SkillLevel.ADVANCED, re.compile(r"\b(confident|advanced|expert|experienced|years)\b", re.I)),
    (
        SkillLevel.INTERMEDIATE,
        re.compile(r"\b(some|intermediate|a bit|basics?|done it|before|okay|ok)\b", re.I),
    ),
)


def _parse_level(raw: str) -> SkillLevel:
    text = raw.strip().lower()
    try:
        return SkillLevel(text)
    except ValueError:
        pass
    for level, words in LEVEL_WORDS:
        if words.search(text):
            return level
    raise InvalidAnswerError("level", "Please choose one of the experience options.")


def _parse_future_date(question_id: str, raw: str, today: date) -> date:
    try:
        value = date.fromisoformat(raw.strip()[:10])
    except ValueError as error:
        raise InvalidAnswerError(question_id, "Please pick a date from the calendar.") from error
    if value < today:  # today is fine: "by tonight" (the clarifier lets it through only when said)
        raise InvalidAnswerError(question_id, "Please pick today or a later date.")
    if value > today + timedelta(days=MAX_DAYS_AHEAD):
        raise InvalidAnswerError(question_id, "Please pick a date within the next two years.")
    return value


def _parse_int(question_id: str, raw: str, low: int, high: int) -> int:
    try:
        value = int(raw.strip())
    except ValueError as error:
        raise InvalidAnswerError(question_id, "Please choose one of the options.") from error
    if not low <= value <= high:
        raise InvalidAnswerError(question_id, f"Please choose a number from {low} to {high}.")
    return value
