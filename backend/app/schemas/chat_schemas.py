"""
chat_schemas.py — The shapes of chat requests and of the plan preview the chat shows.

Called by: api/routes/chat_routes.py, services/chat_service.py, services/plan_service.py
Calls:     pydantic
Tested in: tests/unit/services/test_plan_service.py, tests/unit/services/test_chat_service.py
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


class ChatMessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(default=None, max_length=80)
    # The notes (PDFs) attached in the composer; they stay attached while listed here.
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)
    # Sent from the Library's "Ask your files" box: the question is answered from the files.
    ask_files: bool = False


class ResumeIn(BaseModel):
    """Exactly one of: answers to questions, an approval, or a change request."""

    answers: dict[str, str] | None = None
    approve: bool | None = None
    feedback: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def one_kind(self) -> ResumeIn:
        given = [self.answers is not None, self.approve is True, bool(self.feedback)]
        if sum(given) != 1:
            raise ValueError("Send answers, approve=true, or feedback - exactly one of them.")
        return self


class ImageOut(BaseModel):
    url: str
    alt: str
    source: str  # unsplash | illustration
    credit_name: str | None = None
    fallback_url: str | None = None  # the illustration, if the photo doesn't load
    credit_url: str | None = None


class PreviewStep(BaseModel):
    position: int
    title: str
    description: str
    est_minutes: int
    optional: bool
    source_ref: dict[str, Any] | None
    latest_by: datetime | None = None  # countdown plans
    image: ImageOut | None = None  # an itinerary's day card photo (Unsplash), when there is one


class PreviewSession(BaseModel):
    step_position: int
    title: str
    starts_at: datetime
    ends_at: datetime


class TripDayOut(BaseModel):
    """A day of the trip on its real date ("Day 1: arrive", Fri 25 Dec), saved as an all-day entry."""

    step_position: int
    title: str
    day: date


class FeasibilityOut(BaseModel):
    label: str  # realistic | at_risk | unrealistic (skills/feasibility.py)
    reasons: list[str] = Field(default_factory=list)
    fix: str | None = None
    wellbeing: str | None = None  # the "your days are already very full" warning


class LinkOut(BaseModel):
    kind: str  # flight | train | bus | hotel | visa | tickets | resource
    label: str
    url: str
    source: str  # "template" (skills/link_builder.py) or "search: <query>"


class BudgetLineOut(BaseModel):
    label: str
    percent: int
    amount_inr: int


class BudgetOut(BaseModel):
    total_inr: int  # the user's own number
    per_person: bool
    lines: list[BudgetLineOut]


class PlanPreviewOut(BaseModel):
    title: str
    domain: str
    plan_shape: str
    summary: str
    steps: list[PreviewStep]
    sessions: list[PreviewSession]  # every session that would be booked
    trip_days: list[TripDayOut] = Field(default_factory=list)  # an itinerary's days, on their dates
    fits: bool
    needed_minutes: int
    available_minutes: int
    leftover_minutes: int
    options: list[str]  # when it doesn't fit: more_time | later_date | drop_optional
    ends_on: datetime  # the deadline / fixed date / end of the routine
    care_area: str | None = None
    care_note: str | None = None
    notes: list[str] = Field(default_factory=list)  # fixed notes from skills/care_rules.py ("Good to know")
    disclaimer: str
    flags: list[str] = Field(default_factory=list)
    feasibility: FeasibilityOut | None = None
    links: list[LinkOut] = Field(default_factory=list)  # "Book and do"
    budget: BudgetOut | None = None
    image: ImageOut | None = None
    # Shown as soon as the Planner finishes (checking=true, Approve waits); the final plan follows with
    # checking=false, and improved=true when the Critic's fix-up pass changed some steps.
    checking: bool = False
    improved: bool = False


class ChatLineOut(BaseModel):
    role: str  # user | assistant
    text: str


class ChatItemOut(BaseModel):
    """One thing the chat showed, in order (migration 0016): user | assistant | questions | answers |
    plan | plan_change | picked_up | booked, with what was shown."""

    kind: str
    payload: dict[str, Any]
    at: datetime


class ChatSummaryOut(BaseModel):
    """One past chat in "Recent chats" and the Chats view."""

    thread_id: str
    title: str
    title_source: str  # auto | user (renamed: AIm never changes it again)
    goal_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ChatRenameIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class ChatHistoryOut(BaseModel):
    """GET /chat/{thread_id}: the conversation so far and what AIm is waiting for, if anything."""

    thread_id: str
    lines: list[ChatLineOut]
    questions: list[dict[str, Any]] | None = None
    round: int = 0
    assumed: list[dict[str, Any]] = Field(default_factory=list)  # "I assumed..." chips
    optional: bool = False  # the pending questions are the optional extras
    plan: PlanPreviewOut | None = None
    goal_id: str | None = None  # set once the plan was booked
    picked_up: list[dict[str, str]] = Field(default_factory=list)  # facts AIm took from the user's words
    title: str | None = None  # the chat's title (migration 0016); None for a chat from before 0016
    items: list[ChatItemOut] = Field(default_factory=list)  # the full transcript, when it was recorded
