"""
chat_repository.py — SQL for past chats (migration 0016): list, search, rename, delete, and the
transcript items in order.

Called by: services/chat_history_service.py
Calls:     SQLAlchemy, models/chat.py
Tested in: tests/integration/test_chats.py

No "WHERE user_id = ..." for security: row-level security already limits every query to the current
user's chats. Filters here are for meaning.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.models.chat import Chat, ChatItem


def get_chat(db: Session, thread_id: str) -> Chat | None:
    return db.get(Chat, thread_id)


def create_chat(db: Session, thread_id: str, user_id: uuid.UUID, title: str, now: datetime) -> Chat:
    chat = Chat(thread_id=thread_id, user_id=user_id, title=title, created_at=now, updated_at=now)
    db.add(chat)
    db.flush()
    return chat


def list_chats(db: Session, query: str | None = None, limit: int = 100) -> list[Chat]:
    stmt = select(Chat)
    if query:
        like = f"%{query.replace('%', '').replace('_', '')}%"
        in_items = select(ChatItem.thread_id).where(
            ChatItem.kind.in_(("user", "assistant")), ChatItem.payload["text"].astext.ilike(like)
        )
        stmt = stmt.where(or_(Chat.title.ilike(like), Chat.thread_id.in_(in_items)))
    return list(db.scalars(stmt.order_by(Chat.updated_at.desc()).limit(limit)))


def add_items(db: Session, chat: Chat, items: list[tuple[str, dict[str, Any]]], now: datetime) -> None:
    for kind, payload in items:
        db.add(ChatItem(thread_id=chat.thread_id, user_id=chat.user_id, kind=kind, payload=payload))
    chat.updated_at = now
    db.flush()


def items(db: Session, thread_id: str) -> list[ChatItem]:
    return list(db.scalars(select(ChatItem).where(ChatItem.thread_id == thread_id).order_by(ChatItem.id)))


def delete_chat(db: Session, thread_id: str) -> bool:
    result = db.execute(delete(Chat).where(Chat.thread_id == thread_id))
    return bool(getattr(result, "rowcount", 0))
