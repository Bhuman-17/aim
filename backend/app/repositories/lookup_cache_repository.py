"""
lookup_cache_repository.py — SQL for the shared trip-extras cache (migration 0022).

Called by: services/trip_service.py (through its LookupStore adapter)
Calls:     SQLAlchemy, models/lookup_cache.py
Tested in: tests/integration/test_trip_cache.py
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.lookup_cache import LookupCache


def get_fresh(db: Session, key_hash: str, newer_than: datetime) -> LookupCache | None:
    return db.scalar(
        select(LookupCache).where(LookupCache.key_hash == key_hash, LookupCache.fetched_at > newer_than)
    )


def put(db: Session, key_hash: str, kind: str, value: Any) -> None:
    statement = insert(LookupCache).values(key_hash=key_hash, kind=kind, value=value)
    db.execute(
        statement.on_conflict_do_update(
            index_elements=[LookupCache.key_hash],
            set_={"value": statement.excluded.value, "fetched_at": func.now()},
        )
    )


def max_age_cutoff(now: datetime, seconds: int) -> datetime:
    return now - timedelta(seconds=seconds)
