"""
space.py — The `spaces` and `memberships` tables.

Called by: repositories/space_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_row_level_security.py

A space is where goals and events live. Every user gets one personal space on first sign-in;
team spaces (Day 6) can have many members. A membership says who is in a space and their role.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class SpaceKind(StrEnum):
    PERSONAL = "personal"
    TEAM = "team"


class MemberRole(StrEnum):
    OWNER = "owner"
    LEAD = "lead"
    MEMBER = "member"
    VIEWER = "viewer"


class Space(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "spaces"

    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(200))
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class Membership(Base):
    __tablename__ = "memberships"

    space_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("spaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
