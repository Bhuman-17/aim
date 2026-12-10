"""
memory_service.py — The Memory Keeper's service: learn facts after a chat turn, show them on the
"You" page, let the user edit and delete each one, and hand them to the agents.

Called by: services/chat_service.py (remember, known_facts), api/routes/me_routes.py (/me/facts)
Calls:     agents/memory_agent.py (FAST model), skills/memory_rules.py, repositories/fact_repository.py
Tested in: tests/unit/services/test_memory_service.py, tests/integration/test_user_facts.py

Rules:
  * The model proposes; skills/memory_rules.py decides. Health details are stored only when the
    user's own message asks AIm to remember them.
  * One value per key (moving city replaces home_city). The user's own edits are `source = user`
    and are never trimmed to make room for chat-learned facts.
  * Learning happens after the reply has been sent, in its own short transaction; a failure there
    is logged and never reaches the user.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager

from app.agents import memory_agent
from app.agents.llm import LlmGateway
from app.core.errors import NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.repositories import fact_repository
from app.schemas.me_schemas import FactIn, FactOut, FactUpdate
from app.skills.memory_rules import MAX_FACTS, FactProposal, accept, clean_key

logger = logging.getLogger(__name__)

OpenContext = Callable[[], AbstractContextManager[UserContext]]
MIN_MESSAGE_CHARS = 8  # "ok", "thanks": nothing to learn, no model call


def known_facts(ctx: UserContext) -> dict[str, str]:
    return {f.key: f.value for f in fact_repository.list_facts(ctx.db)}


def facts_note(facts: dict[str, str]) -> str:
    """For the agents' profile note. Health facts are included only because the user asked to save them."""
    if not facts:
        return ""
    return "Saved facts about the user: " + "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in facts.items())


def remember(open_ctx: OpenContext, llm: LlmGateway, message: str) -> int:
    """Learns from one user message. Returns how many facts were saved or changed."""
    if len(message.strip()) < MIN_MESSAGE_CHARS:
        return 0
    try:
        with open_ctx() as ctx:
            known = known_facts(ctx)
        out = memory_agent.extract(llm, message, known)  # no transaction held during the model call
        accepted = [a for f in out.facts if (a := accept(FactProposal(f.key, f.value, f.category), message))]
        forget = [k for k in (clean_key(key) for key in out.forget) if k]
        if not accepted and not forget:
            return 0
        with open_ctx() as ctx:
            fact_repository.delete_keys(ctx.db, forget)
            changed = 0
            for fact in accepted:
                if known.get(fact.key) == fact.value:
                    continue
                fact_repository.upsert_fact(ctx.db, ctx.user_id, fact.key, fact.value, fact.category, "chat")
                changed += 1
            fact_repository.trim_chat_facts(ctx.db, MAX_FACTS)
        return changed + len(forget)
    except Exception as error:  # noqa: BLE001 - memory is a bonus; it must never break the chat
        logger.warning("Memory Keeper skipped a message (%s)", type(error).__name__)
        return 0


def list_facts(ctx: UserContext) -> list[FactOut]:
    return [FactOut.model_validate(f) for f in fact_repository.list_facts(ctx.db)]


def add_fact(ctx: UserContext, data: FactIn) -> FactOut:
    """The user typed a fact on the "You" page: stored as they wrote it (their choice, health included)."""
    key = clean_key(data.key)
    if key is None:
        raise ValidationFailedError("Give the fact a short name, like 'home city'.")
    fact_repository.upsert_fact(ctx.db, ctx.user_id, key, data.value.strip(), data.category, "user")
    ctx.db.flush()
    saved = next(f for f in fact_repository.list_facts(ctx.db) if f.key == key)
    return FactOut.model_validate(saved)


def update_fact(ctx: UserContext, fact_id: uuid.UUID, data: FactUpdate) -> FactOut:
    fact = fact_repository.get_fact(ctx.db, fact_id)
    if fact is None:
        raise NotFoundError("That fact doesn't exist (or isn't yours).")
    fact.value = data.value.strip()
    fact.source = "user"
    ctx.db.flush()
    ctx.db.refresh(fact)
    return FactOut.model_validate(fact)


def delete_fact(ctx: UserContext, fact_id: uuid.UUID) -> None:
    if not fact_repository.delete_fact(ctx.db, fact_id):
        raise NotFoundError("That fact doesn't exist (or isn't yours).")
