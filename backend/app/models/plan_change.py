"""
plan_change.py — The `plan_changes` table: every proposed or applied change to a plan.

Called by: repositories/plan_change_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_replan_flow.py (Day 3)

`before` and `after` hold the affected sessions as JSON. This one table gives us three
features: the before/after preview, "approve", and one-tap undo (apply `before` again).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class PlanChangeStatus(StrEnum):
    PROPOSED = "proposed"
    APPLIED = "applied"
    REJECTED = "rejected"
    UNDONE = "undone"


class PlanChange(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "plan_changes"

    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("goals.id", ondelete="CASCADE")
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)
    before: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    after: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(16), default=PlanChangeStatus.PROPOSED)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
