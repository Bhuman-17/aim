"""
photo_cache_repository.py — SQL for the shared Unsplash cache (migration 0018).

Called by: services/plan_service.py (through its PhotoStore adapter)
Calls:     SQLAlchemy, models/photo_cache.py
Tested in: tests/integration/test_photo_cache.py
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.photo_cache import PhotoCache


def get(db: Session, query_hash: str) -> PhotoCache | None:
    return db.scalar(select(PhotoCache).where(PhotoCache.query_hash == query_hash))


def put(db: Session, query_hash: str, photo: dict[str, Any] | None) -> None:
    statement = insert(PhotoCache).values(query_hash=query_hash, photo=photo)
    db.execute(
        statement.on_conflict_do_update(
            index_elements=[PhotoCache.query_hash],
            set_={"photo": statement.excluded.photo, "fetched_at": func.now()},
        )
    )
