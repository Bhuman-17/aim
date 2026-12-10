"""
test_memory_service.py — The Memory Keeper learns from a message, updates one value per key,
forgets on request, never stores unasked health details, and never breaks the chat.

Called by: pytest
Calls:     app/services/memory_service.py (fact_repository replaced by an in-memory fake), fake LLM
Tested in: (this file)
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest

from app.agents.schemas import MemoryOutput, RememberedFact
from app.services import memory_service
from tests.fakes.fake_llm import FakeLlm


class Store:
    def __init__(self, **facts: str) -> None:
        self.rows: dict[str, SimpleNamespace] = {
            k: SimpleNamespace(id=uuid.uuid4(), key=k, value=v, category="home", source="chat")
            for k, v in facts.items()
        }

    def list_facts(self, db: Any) -> list[SimpleNamespace]:
        return list(self.rows.values())

    def upsert_fact(self, db: Any, user_id: Any, key: str, value: str, category: str, source: str) -> None:
        self.rows[key] = SimpleNamespace(
            id=uuid.uuid4(), key=key, value=value, category=category, source=source
        )

    def delete_keys(self, db: Any, keys: list[str]) -> int:
        return sum(1 for k in keys if self.rows.pop(k, None))

    def trim_chat_facts(self, db: Any, keep: int) -> None:
        pass


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    fake = Store(home_city="Pune")
    for name in ("list_facts", "upsert_fact", "delete_keys", "trim_chat_facts"):
        monkeypatch.setattr(memory_service.fact_repository, name, getattr(fake, name))
    return fake


@contextmanager
def open_ctx():
    yield SimpleNamespace(db=None, user_id=uuid.uuid4())


def llm(*facts: RememberedFact, forget: list[str] | None = None) -> FakeLlm:
    return FakeLlm({"MemoryOutput": [MemoryOutput(facts=list(facts), forget=forget or [])]})


def test_moving_city_replaces_the_one_value(store: Store) -> None:
    fake = llm(RememberedFact(key="home_city", value="Bangalore", category="home"))
    assert memory_service.remember(open_ctx, fake, "I've moved to Bangalore.") == 1
    assert {k: r.value for k, r in store.rows.items()} == {"home_city": "Bangalore"}


def test_health_detail_is_not_saved_unless_asked(store: Store) -> None:
    fake = llm(RememberedFact(key="condition", value="diabetes", category="health"))
    assert memory_service.remember(open_ctx, fake, "Plan my meals, I have diabetes") == 0
    assert "condition" not in store.rows


def test_forget_removes_the_key(store: Store) -> None:
    assert memory_service.remember(open_ctx, llm(forget=["Home City"]), "Forget where I live please") == 1
    assert store.rows == {}


def test_short_messages_make_no_model_call(store: Store) -> None:
    fake = llm()
    assert memory_service.remember(open_ctx, fake, "ok") == 0
    assert fake.calls == []


def test_a_failing_model_never_breaks_the_chat(store: Store) -> None:
    assert memory_service.remember(open_ctx, FakeLlm({}), "I live in Pune and wake at 6") == 0


def test_facts_note_lists_saved_facts() -> None:
    assert memory_service.facts_note({"home_city": "Pune"}) == "Saved facts about the user: home city: Pune"
    assert memory_service.facts_note({}) == ""
