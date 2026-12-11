"""
lookup_cache.py — The `lookup_cache` table (migration 0022): trip-extras answers (place, weather, rate)
shared by everyone, keyed by a hash so no place text is kept.

Called by: repositories/lookup_cache_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_trip_cache.py
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CHAR, DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LookupCache(Base):
    __tablename__ = "lookup_cache"

    key_hash: Mapped[str] = mapped_column(CHAR(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    value: Mapped[Any] = mapped_column(JSONB(none_as_null=True), nullable=True)  # None = not found
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
