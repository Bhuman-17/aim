"""
goal_revision.py — The `goal_revisions` table (migration 0017): a change to a booked plan with the
before / after snapshots that make Approve and Undo possible.

Called by: repositories/goal_revision_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_goal_edits.py
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin


class GoalRevision(IdMixin, Base):
    __tablename__ = "goal_revisions"

    goal_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("goals.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(8))  # page | chat
    status: Mapped[str] = mapped_column(String(10), default="proposed")
    summary: Mapped[list[str]] = mapped_column(JSONB, default=list)
    before: Mapped[dict[str, Any]] = mapped_column(JSONB)
    after: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
