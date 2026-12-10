"""
fact_repository.py — Reads and writes `user_facts` (the Memory Keeper's table, migration 0011).

Called by: services/memory_service.py
Calls:     models/user_fact.py
Tested in: tests/integration/test_user_facts.py

Row-level security already limits every query to the signed-in user; `user_id` is still passed on
writes because the policy's WITH CHECK needs it to match.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.user_fact import UserFact


def list_facts(db: Session) -> list[UserFact]:
    return list(db.scalars(select(UserFact).order_by(UserFact.category, UserFact.key)))


def get_fact(db: Session, fact_id: uuid.UUID) -> UserFact | None:
    return db.get(UserFact, fact_id)


def upsert_fact(db: Session, user_id: uuid.UUID, key: str, value: str, category: str, source: str) -> None:
    """One value per key: a new value for the same key replaces the old one."""
    statement = insert(UserFact).values(
        user_id=user_id, key=key, value=value, category=category, source=source
    )
    db.execute(
        statement.on_conflict_do_update(
            index_elements=["user_id", "key"],
            set_={"value": value, "category": category, "source": source, "updated_at": func.now()},
        )
    )


def delete_fact(db: Session, fact_id: uuid.UUID) -> bool:
    result = db.execute(delete(UserFact).where(UserFact.id == fact_id))
    return bool(result.rowcount)  # type: ignore[attr-defined]


def delete_keys(db: Session, keys: list[str]) -> int:
    if not keys:
        return 0
    result = db.execute(delete(UserFact).where(UserFact.key.in_(keys)))
    return int(result.rowcount)  # type: ignore[attr-defined]


def trim_chat_facts(db: Session, keep: int) -> None:
    """Keep the newest `keep` facts; the oldest chat-learned ones go first (user-typed ones stay)."""
    facts = list(db.scalars(select(UserFact).order_by(UserFact.updated_at.desc())))
    extra = len(facts) - keep
    for fact in reversed(facts):
        if extra <= 0:
            break
        if fact.source == "chat":
            db.delete(fact)
            extra -= 1
