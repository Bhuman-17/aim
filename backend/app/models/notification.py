"""
notification.py — The `notifications` table (migration 0012): what AIm tells the user it did.

Called by: repositories/notification_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_autonomy.py

An Autopilot move creates one, linked to the plan change it can undo. Row-level security keeps
every notification private to its user.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class Notification(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    # autopilot_moved | plan_change | info | session_soon | deadline_soon | goal_at_risk (0014)
    kind: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(1000), default="")
    plan_change_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("plan_changes.id", ondelete="SET NULL"), default=None
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    dedupe_key: Mapped[str | None] = mapped_column(String(120), default=None)  # one per key per user
    link: Mapped[str | None] = mapped_column(
        String(200), default=None
    )  # where it opens: /calendar, /goals/..
