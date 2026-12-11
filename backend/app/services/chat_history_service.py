"""
chat_history_service.py — Past chats (migration 0016): record each turn of a conversation, give it a
tidy title, and list / search / rename / delete chats.

A turn is what the chat screen showed, in order: the user's message (or answers, or "change this"),
AIm's messages, question cards, the plan card, re-plan proposals, "booked". Recording never breaks the
chat itself: if it fails, the conversation still works and the error goes to the log.

Titles (skills/chat_title.py): from the first message at first, then from the plan with the dates the
user gave ("Dubai family trip, 25–31 Dec"), unless the user renamed the chat; a rename always wins.

Called by: services/chat_service.py (record, transcript), api/routes/chat_routes.py (list, rename,
           delete)
Calls:     repositories/chat_repository.py, skills/chat_title.py
Tested in: tests/integration/test_chats.py, tests/unit/services/test_chat_service.py
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Any

from app.core.errors import NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.repositories import chat_repository
from app.schemas.chat_schemas import ChatItemOut, ChatSummaryOut
from app.skills import chat_title

logger = logging.getLogger(__name__)

OpenContext = Callable[[], AbstractContextManager[UserContext]]
KINDS = {"user", "assistant", "questions", "answers", "plan", "plan_change", "picked_up", "booked"}


@dataclass
class Turn:
    """What one request added to a conversation, collected while it streams."""

    items: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    first_message: str | None = None  # the user's words, for a title from the message
    plan_title: str | None = None  # set when the turn produced a plan card
    goal_id: str | None = None

    def add(self, kind: str, payload: dict[str, Any]) -> None:
        if kind in KINDS:
            self.items.append((kind, payload))


def plan_dates(extracted: dict[str, Any]) -> tuple[Any, Any]:
    """The dates the user gave (never the model's): start/end, or just a deadline."""
    start = chat_title.parse_day(extracted.get("start_date") or extracted.get("date"))
    end = chat_title.parse_day(
        extracted.get("end_date") or extracted.get("return_date") or extracted.get("deadline")
    )
    if start is None and end is not None and not extracted.get("end_date"):
        return None, end  # a deadline only: "by 14 Feb"
    return start, end


def record(
    open_ctx: OpenContext, thread_id: str, turn: Turn, extracted: dict[str, Any], user_text: str
) -> None:
    """Save the turn and keep the title up to date. Errors are logged, never raised."""
    if not turn.items:
        return
    try:
        with open_ctx() as ctx:
            now = ctx.now()
            chat = chat_repository.get_chat(ctx.db, thread_id)
            if chat is None:
                title = chat_title.from_message(turn.first_message or user_text)
                chat = chat_repository.create_chat(ctx.db, thread_id, ctx.user_id, title, now)
            if turn.plan_title and chat.title_source == "auto":
                start, end = plan_dates(extracted)
                chat.title = chat_title.from_plan(turn.plan_title, start, end, user_text)
            if turn.goal_id:
                chat.goal_id = uuid.UUID(turn.goal_id)
            chat_repository.add_items(ctx.db, chat, turn.items, now)
    except Exception as error:  # noqa: BLE001 - the chat must keep working; the transcript is extra
        logger.warning("Chat transcript not saved: %s", type(error).__name__)


def _summary(chat: Any) -> ChatSummaryOut:
    return ChatSummaryOut(
        thread_id=chat.thread_id,
        title=chat.title,
        title_source=chat.title_source,
        goal_id=chat.goal_id,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
    )


def list_chats(ctx: UserContext, query: str | None = None, limit: int = 100) -> list[ChatSummaryOut]:
    q = (query or "").strip()[:100] or None
    return [_summary(c) for c in chat_repository.list_chats(ctx.db, q, max(1, min(limit, 200)))]


def get_title(ctx: UserContext, thread_id: str) -> str | None:
    chat = chat_repository.get_chat(ctx.db, thread_id)
    return chat.title if chat else None


def transcript(ctx: UserContext, thread_id: str) -> list[ChatItemOut]:
    return [
        ChatItemOut(kind=i.kind, payload=i.payload, at=i.created_at)
        for i in chat_repository.items(ctx.db, thread_id)
    ]


def rename(ctx: UserContext, thread_id: str, title: str) -> ChatSummaryOut:
    clean = chat_title.clean_user_title(title)
    if clean is None:
        raise ValidationFailedError("Please enter a title.")
    chat = chat_repository.get_chat(ctx.db, thread_id)
    if chat is None:
        raise NotFoundError("Conversation")
    chat.title, chat.title_source = clean, "user"
    ctx.db.flush()
    return _summary(chat)


def delete(ctx: UserContext, thread_id: str) -> bool:
    """Deletes the chat's title and transcript; chat_service also deletes its checkpoints."""
    return chat_repository.delete_chat(ctx.db, thread_id)
