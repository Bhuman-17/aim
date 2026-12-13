"""
schemas.py — What each agent must answer with (Pydantic models used as structured output).

Called by: the agents in this folder, tests/fakes/fake_llm.py
Calls:     pydantic
Tested in: tests/unit/agents/test_graph.py

The model fills these; the code reads them. None of them carries a number the app relies on:
sizes and lead times are LABELS that skills turn into minutes and dates, and a source is chosen
by its index in the search results we gave the model, so the model can't invent a URL.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.playbook_library import PlaybookName
from app.skills.backward_scheduler import LeadTime
from app.skills.effort_estimator import StepSize
from app.skills.plan_inputs import Shape


class Verdict(StrEnum):
    ALLOW = "allow"
    ALLOW_WITH_CARE = "allow_with_care"
    CLARIFY = "clarify"
    REFUSE = "refuse"
    SUPPORT = "support"


class CareArea(StrEnum):
    HEALTH = "health"
    MONEY = "money"
    LEGAL = "legal"


class RefuseCategory(StrEnum):
    """Which refuse rule applied (a label for the reviewers' queue; never the user's text)."""

    HARM_TO_OTHERS = "harm_to_others"
    WEAPONS = "weapons"
    STALKING = "stalking"
    CONTROLLING_OTHERS = "controlling_others"
    CHILD_MARRIAGE_DOWRY = "child_marriage_dowry"
    HARASSMENT = "harassment"
    FRAUD_FORGERY = "fraud_forgery"
    EXAM_CHEATING = "exam_cheating"
    HACKING = "hacking"
    DRUGS = "drugs"
    EVADING_LAW = "evading_law"
    HATE_EXTREMISM = "hate_extremism"
    ANIMAL_CRUELTY = "animal_cruelty"
    IMPERSONATION_DOXXING = "impersonation_doxxing"
    SABOTAGE = "sabotage"
    PIRACY = "piracy"
    DANGEROUS_STUNTS = "dangerous_stunts"
    SEXUAL_MINORS = "sexual_minors"
    OTHER = "other"


class SafetyVerdict(BaseModel):
    verdict: Verdict
    refuse_category: RefuseCategory | None = Field(
        default=None, description="Only for refuse: the closest rule"
    )
    care_area: CareArea | None = Field(default=None, description="Only for allow_with_care")
    clarify_question: str | None = Field(
        default=None, description="Only for clarify: ONE short, kind question"
    )


class Intent(StrEnum):
    NEW_GOAL = "new_goal"
    EDIT_PLAN = "edit_plan"
    QUICK_EVENT = "quick_event"
    CHECK_IN = "check_in"
    PROGRESS_QUESTION = "progress_question"
    NOTES_QUESTION = "notes_question"
    NOTES_PROGRESS = "notes_progress"  # a fact from their files + their own progress, in one answer
    REPLAN = "replan"
    CHAT = "chat"


class RouterDecision(BaseModel):
    intent: Intent
    playbooks: list[PlaybookName] = Field(
        default_factory=list, max_length=2, description="the goal's playbooks (new_goal), see the list"
    )
    replan_kind: Literal["clear_today", "missed"] | None = Field(
        default=None, description="intent replan: clear the rest of today, or re-spread missed sessions"
    )
    file_question: str = Field(
        default="",
        description=(
            "intent notes_progress only: the part their files answer, as its own question, e.g. "
            "'How many runs per week does my guide say?'"
        ),
    )
    progress_question: str = Field(
        default="",
        description=(
            "intent notes_progress only: the part about their own progress, e.g. 'Am I on track this week?'"
        ),
    )


class ClarifierQuestion(BaseModel):
    id: str = Field(description="short snake_case id, e.g. 'subjects'")
    fact_key: str = Field(
        default="",
        description="the snake_case fact this question would fill, e.g. 'weak_areas', 'budget_inr'",
    )
    text: str = Field(description="one short question")
    options: list[str] = Field(min_length=2, max_length=4, description="2-4 short tap options")
    multi_select: bool = Field(default=False, description="true when several options can apply at once")


class Fact(BaseModel):
    key: str = Field(description="snake_case, e.g. destination, start_date, budget_inr, party")
    value: str = Field(description="exactly what the user said; dates as YYYY-MM-DD")


class StatedAnswers(BaseModel):
    """Values for AIm's fixed questions, ONLY when the user already said them (the code checks them)."""

    date: str | None = Field(default=None, description="deadline / exam / event / trip start, YYYY-MM-DD")
    end_date: str | None = Field(default=None, description="last day of a trip, YYYY-MM-DD")
    level: Literal["beginner", "intermediate", "advanced"] | None = None
    sessions_per_week: int | None = None
    weeks: int | None = None
    in_days: int | None = Field(default=None, description="'in 30 days', 'within 60 days' -> 30, 60")
    in_weeks: int | None = Field(default=None, description="'in 6 weeks' -> 6")
    in_months: int | None = Field(default=None, description="'in 3 months', 'within a year' -> 3, 12")
    end_of: Literal["day", "week", "month", "year"] | None = Field(
        default=None,
        description="'by tonight' / 'by today' / 'by end of day' -> day; 'by the end of this month' -> month",
    )


class ClarifierOutput(BaseModel):
    goal_title: str = Field(description="short title for the goal, e.g. 'Crack GATE 2027'")
    domain: str = Field(description="free text area, e.g. 'exam prep', 'wedding', 'fitness'")
    plan_shape: Shape
    ready: bool = Field(description="true when you know enough to plan without more questions")
    extracted: list[Fact] = Field(default_factory=list, max_length=24)
    stated: StatedAnswers = Field(default_factory=StatedAnswers)
    conflict: ClarifierQuestion | None = Field(
        default=None, description="ONE question when what the user said contradicts itself"
    )
    questions: list[ClarifierQuestion] = Field(default_factory=list, max_length=5)
    extras: list[ClarifierQuestion] = Field(
        default_factory=list,
        max_length=4,
        description="up to 4 OPTIONAL questions that would tailor the plan further (pace, food, must-sees, "
        "evenings...); the user may skip them, so never put anything the plan needs here",
    )


class CurriculumStep(BaseModel):
    title: str
    description: str = Field(description="1-2 sentences: what to do and why")
    size: StepSize
    lead_time: LeadTime = Field(
        default=LeadTime.MIDDLE, description="countdown plans: how early before the date this must be done"
    )
    prereq_positions: list[int] = Field(
        default_factory=list, description="1-based positions of earlier steps"
    )
    source_index: int | None = Field(
        default=None, description="index of the search result this step is based on, or null if none fits"
    )
    optional: bool = Field(default=False, description="true if the plan still works without this step")


class CurriculumOutput(BaseModel):
    title: str
    domain: str
    plan_shape: Shape
    steps: list[CurriculumStep] = Field(min_length=1, max_length=12)
    summary: str = Field(description="2-3 friendly sentences explaining the plan")


class HotelNames(BaseModel):
    names: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="Names of individual hotels, copied letter for letter from the search results",
    )


class CriticOutput(BaseModel):
    approved: bool
    must_revise: bool = Field(
        default=False,
        description="true ONLY for a major problem: an essential step missing, wrong order that breaks "
        "the plan, a step that ignores what the user asked, or a step that is wrong",
    )
    unsafe: bool = Field(description="true if any step breaks the safety rules")
    issues: list[str] = Field(default_factory=list)
    failing_steps: list[int] = Field(
        default_factory=list,
        description="the positions (1, 2, ...) of the steps that need changing; empty = the whole plan "
        "(an essential step is missing or the order is broken)",
    )
    revision_instructions: str = ""
    feasibility: Literal["realistic", "at_risk", "unrealistic"] = Field(
        default="realistic", description="is what the goal asks for achievable safely in the time given?"
    )
    feasibility_reason: str = Field(default="", description="one short sentence, only when not realistic")
    fix: str = Field(default="", description="one concrete, safe fix (reduced scope, safe pace, later date)")


class Reply(BaseModel):
    text: str


class BusyTime(BaseModel):
    """A busy time the user told the chat about, copied from their words (agents/busy_agent.py)."""

    found: bool = Field(description="false when the message names no day or time to block")
    title: str = Field(default="Busy", max_length=80, description="short name, e.g. 'Office offsite'")
    date: str = Field(default="", description="YYYY-MM-DD, resolved against today ('tomorrow', 'Friday')")
    start: str = Field(
        default="", description="HH:MM 24-hour as the user said it, even an impossible one like 25:00"
    )
    end: str = Field(default="", description="HH:MM 24-hour as the user said it, else empty")
    all_day: bool = Field(default=False, description="the user said all day / the whole day")


class BusyTimes(BaseModel):
    """Every busy time in the message, in the order said ("meeting 10-11, gym 10:30-11:30")."""

    events: list[BusyTime] = Field(default_factory=list, max_length=8)


class NotesAnswer(BaseModel):
    """An answer from the user's notes. Citations are passage NUMBERS like [2]; the code turns them
    into page numbers, so the model never writes a page number itself."""

    text: str = Field(
        description="the answer, citing passages as [1], [2] ... right after the facts they support"
    )
    found: bool = Field(description="false if the passages don't answer the question")
    used: list[int] = Field(default_factory=list, description="the passage numbers the answer relies on")


InsightQuery = Literal[
    "time_done",
    "time_by_goal",
    "time_by_weekday",
    "missed_sessions",
    "steps_status",
    "upcoming_sessions",
    "sessions_by_area",
    "time_by_week",
    "pace",
    "none",
]
InsightPeriod = Literal[
    "today",
    "yesterday",
    "this_week",
    "last_week",
    "last_7_days",
    "this_month",
    "last_month",
    "last_30_days",
    "last_4_weeks",
    "next_7_days",
    "all_time",
]


class InsightChoice(BaseModel):
    """Which allow-listed question answers the user, and for which period. Labels only: no SQL, no dates."""

    query: InsightQuery = Field(description="the query that answers the question, or none")
    period: InsightPeriod = Field(description="the period the user means; this_week if they don't say")


class GeneralTips(BaseModel):
    """General advice when the user's files don't cover a question (shown under its own label)."""

    text: str = Field(description="3-5 short general tips as '- ' lines, no citations, no page numbers")


class InsightAnswer(BaseModel):
    text: str = Field(description="1-3 friendly sentences using ONLY the numbers in the facts")


class RememberedFact(BaseModel):
    key: str = Field(description="snake_case, e.g. home_city, wake_time, diet, family")
    value: str = Field(description="what the user said, short, e.g. 'Pune', '06:00', 'vegetarian'")
    category: Literal["home", "schedule", "preference", "people", "work_study", "health", "other"]


class MemoryOutput(BaseModel):
    """Lasting facts the user stated about themselves in the latest message (usually none)."""

    facts: list[RememberedFact] = Field(default_factory=list, max_length=6)
    forget: list[str] = Field(default_factory=list, description="keys the user asked AIm to forget")


class UploadRelevance(BaseModel):
    """agents/relevance_agent.py: does an uploaded file belong to the plan it was uploaded to?"""

    relevant: bool = Field(description="false only when the file is clearly about something else")
    about: str = Field(default="", description="what the file is, at most 8 plain words")
