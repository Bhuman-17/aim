"""
user_fact.py — The `user_facts` table (migration 0011): what AIm remembers about a user.

Called by: repositories/fact_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_user_facts.py

One value per (user, key). Row-level security keeps every fact private to its user.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class UserFact(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "user_facts"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(40))
    value: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(16), default="other")
    source: Mapped[str] = mapped_column(String(8), default="chat")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
