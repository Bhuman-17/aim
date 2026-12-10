"""
feedback.py — The `feedback` (👍/👎 on plans and answers) and `review_items` (the reviewers' queue) tables.

Called by: repositories/review_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_review_queue.py

Migration 0015. A 👎 may carry an excerpt the user chose to share; a 👍 never does. review_items
holds 👎s, Safety Gate refusals (category only, no text, no user) and failed evaluation items.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class Feedback(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "feedback"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))  # plan | answer
    rating: Mapped[str] = mapped_column(String(4))  # up | down
    excerpt: Mapped[str] = mapped_column(String(4000), default="")  # only with a 👎, shared by the user
    note: Mapped[str] = mapped_column(String(1000), default="")


class ReviewItem(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "review_items"

    source: Mapped[str] = mapped_column(String(16))  # feedback | safety | eval
    ref: Mapped[str] = mapped_column(String(160), unique=True)
    feedback_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("feedback.id", ondelete="CASCADE"), default=None
    )
    category: Mapped[str] = mapped_column(String(60), default="")
    summary: Mapped[str] = mapped_column(String(4000), default="")
    status: Mapped[str] = mapped_column(String(12), default="open")  # open | escalated | resolved
    note: Mapped[str] = mapped_column(String(1000), default="")
    handled_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
