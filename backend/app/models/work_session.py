"""
work_session.py — The `work_sessions` table: booked blocks of time to work on a step.

Called by: repositories/work_session_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_plan_flow.py (Day 2)

Named "work session" (not "session") so it is never confused with a database session
(db/session.py) or a login session. In the UI it is simply called a "session".
`actual_minutes` is filled when a session is marked done or partial; comparing it with the
planned length is how Pilot learns each user's calibration factor.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class WorkSessionStatus(StrEnum):
    PLANNED = "planned"
    DONE = "done"
    PARTIAL = "partial"
    MISSED = "missed"


class WorkSession(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "work_sessions"
    __table_args__ = (CheckConstraint("ends_at > starts_at", name="ck_work_sessions_end_after_start"),)

    step_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("steps.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default=WorkSessionStatus.PLANNED)
    actual_minutes: Mapped[int | None] = mapped_column(Integer)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
