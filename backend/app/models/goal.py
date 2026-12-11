"""
goal.py — The `goals` and `goal_answers` tables.

Called by: repositories/goal_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_goal_routes.py (Day 2)

A goal is what the user wants ("Build an agentic RAG project by 13 Jan").
goal_answers stores the Clarifier's questions and the user's answers, so a plan can be
explained later ("we planned 10 h a week because you said evenings only").
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class GoalType(StrEnum):
    STUDY = "study"
    PROJECT = "project"
    WORK = "work"
    TRIP = "trip"
    PERSONAL = "personal"


class PlanShape(StrEnum):
    """How AIm schedules a goal (see CLAUDE.md, "Plan ANY goal")."""

    EFFORT = "effort"  # X hours of work before a deadline (exam, project)
    COUNTDOWN = "countdown"  # tasks with latest-by dates before a fixed date (wedding, move)
    ROUTINE = "routine"  # repeating sessions over weeks, gradually harder (fitness, language)
    ITINERARY = "itinerary"  # day-by-day timetable for fixed dates (trip) - Day 6


class GoalStatus(StrEnum):
    DRAFT = "draft"  # still asking questions / plan not approved
    PLANNED = "planned"  # plan approved, sessions booked
    DONE = "done"
    ARCHIVED = "archived"


class Goal(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "goals"

    space_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("spaces.id", ondelete="CASCADE")
    )
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    goal_type: Mapped[str | None] = mapped_column(String(16))  # optional broad tag
    domain: Mapped[str | None] = mapped_column(String(80))  # free text: "wedding", "fitness"...
    plan_shape: Mapped[str] = mapped_column(String(16), default=PlanShape.EFFORT)
    title: Mapped[str] = mapped_column(String(300))
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    importance: Mapped[str] = mapped_column(String(16), default="normal")
    priority_score: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=GoalStatus.DRAFT)
    # From the approved preview (migration 0013): "Book and do" links and the budget split.
    links: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    budget: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))  # SQL NULL, not JSON null
    area: Mapped[str | None] = mapped_column(String(16))  # life area (migration 0020); NULL for team goals
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GoalAnswer(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "goal_answers"

    goal_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("goals.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
