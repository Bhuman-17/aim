"""
photo_cache.py — The `photo_cache` table (migration 0018): one Unsplash answer per hashed search, shared
by everyone (no user text is kept: the key is a sha256 of the normalised search words).

Called by: repositories/photo_cache_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_photo_cache.py
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CHAR, DateTime, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PhotoCache(Base):
    __tablename__ = "photo_cache"

    query_hash: Mapped[str] = mapped_column(CHAR(64), primary_key=True)
    photo: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)  # None = no result
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
