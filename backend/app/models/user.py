"""
user.py — The `users` table: one row per person who has signed in.

Called by: repositories/user_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_row_level_security.py

`auth_sub` is Auth0's permanent id for the person; `id` is AIm's own id used everywhere else.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class User(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "users"

    auth_sub: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[str | None] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(200))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
