"""
common.py — Shared helpers for the agents: their dependencies, prompts and the conversation text.

Called by: every *_agent.py in this folder and agents/graph.py
Calls:     agents/llm.py (types only), integrations/web_search.py (types only)
Tested in: tests/unit/agents/test_graph.py

AgentDeps travels in the LangGraph run config (config["configurable"]["deps"]), not in the saved
state, so the model client, the search clients and today's date are never written to the database.
`notes` searches the user's uploaded PDFs (services/document_service.py NotesSearcher); it opens
its own short database transaction per search.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any, Protocol

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.llm import LlmGateway
from app.integrations.web_search import WebSearch

PROMPTS_DIR = Path(__file__).parent / "prompts"
MAX_CLARIFY_ROUNDS = 2
MAX_QUESTIONS_PER_ROUND = 3
CONVERSATION_WINDOW = 20  # the agents see the last 20 messages


class NotePassage(Protocol):
    """One passage of the user's notes (read-only; rag/retriever.py Passage)."""

    @property
    def document_id(self) -> str: ...
    @property
    def document_title(self) -> str: ...
    @property
    def page(self) -> int: ...
    @property
    def text(self) -> str: ...


class NotesSearch(Protocol):
    def search(self, question: str, document_ids: list[str] | None = None) -> Sequence[NotePassage]: ...
    def has_notes(self) -> bool: ...  # the user has uploaded at least one document
    def titles(self) -> list[str]: ...  # the titles of the user's uploaded documents


class InsightFacts(Protocol):
    @property
    def period_label(self) -> str: ...
    @property
    def lines(self) -> list[str]: ...  # facts written by code, e.g. "Biology: 3 h 20 min done"


class LinkLookup(Protocol):
    """Which links open a working page (integrations/link_check.py LinkChecker)."""

    def alive(self, urls: Iterable[str]) -> set[str]: ...


class ChatReplanner(Protocol):
    """Re-plans for the asking user (services/chat_service.py ChatReplanner): the change as JSON
    (PlanChangeOut), or None when there is nothing to move."""

    def clear_today(self) -> dict[str, Any] | None: ...
    def clear_days(self, first: str, last: str, only: list[str] | None = None) -> dict[str, Any] | None:
        """Moves every session from `first` to `last` (ISO dates, both included) after `last`; with
        `only`, just the sessions on those days."""
        ...

    def respread_missed(self) -> dict[str, Any] | None: ...
    def busy_on(self, day: str) -> list[tuple[str, str, str]]:
        """The events already in the calendar on `day` (ISO date): (title, "HH:MM", "HH:MM")."""
        ...

    def add_busy(self, title: str, day: str, start: str, end: str, all_day: bool) -> dict[str, Any]:
        """Adds the busy time to the calendar: {"event": {...}, "plan_change": change-or-None}.
        Raises skills/busy_time.BusyTimeError (a message for the user) when the time isn't valid."""
        ...


@dataclass(frozen=True)
class AreaSessions:
    """One life area's sessions in a period, counted by the database (insights "sessions_by_area")."""

    area: str  # office | learning | travel | fitness | family | personal
    name: str  # what the user calls it ("Fitness", or their rename)
    planned: int
    done: int  # done or partly done


class InsightsLookup(Protocol):
    """Runs ONE allow-listed progress query for the asking user (services/insights_service.py)."""

    def describe(self) -> list[tuple[str, str]]: ...
    def run(self, query: str, period: str) -> InsightFacts: ...
    def area_sessions(self, period: str) -> list[AreaSessions]:
        """Sessions planned and done per life area in the period (only areas with sessions)."""
        ...


@dataclass(frozen=True)
class AgentDeps:
    llm: LlmGateway
    search: WebSearch
    today: date  # in the user's time zone
    preferences_note: str = "no preferences saved yet"
    profile_note: str = ""  # what AIm knows about the user: saved facts and active goals (no health data)
    memory: dict[str, str] = field(default_factory=dict)  # saved facts (key -> value), e.g. home_city
    notes: NotesSearch | None = None  # the user's uploaded notes (None in tests that don't need them)
    insights: InsightsLookup | None = None  # the user's own progress numbers (allow-listed SQL)
    links: LinkLookup | None = None  # drops dead search links (None in tests: no network)
    replanner: ChatReplanner | None = None  # clear my day / missed days / a busy time (None in most tests)
    evening: bool = False  # it is 6 pm or later for the user: today is nearly over
    first_name: str = ""  # what the user asked to be called (users.display_name), for the voice


def deps_from(config: RunnableConfig) -> AgentDeps:
    deps = (config.get("configurable") or {}).get("deps")
    if not isinstance(deps, AgentDeps):
        raise RuntimeError("AgentDeps missing from the run config")
    return deps


@cache
def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}_prompt.md").read_text(encoding="utf-8")


def voice(deps: AgentDeps) -> str:
    """AIm's voice (docs/VOICE.md), added to every prompt that writes words the user reads."""
    hint = (
        f"their first name is {deps.first_name}"
        if deps.first_name
        else "you don't know their name: never guess or invent one"
    )
    return load_prompt("voice").replace("{name_hint}", hint)


def conversation(state: Mapping[str, Any]) -> list[BaseMessage]:
    """The recent user and assistant messages (what the agents read)."""
    messages: list[BaseMessage] = [
        m for m in state.get("messages", []) if isinstance(m, HumanMessage | AIMessage)
    ]
    return messages[-CONVERSATION_WINDOW:]


def user_text(state: Mapping[str, Any], last: int = 6) -> str:
    """The user's recent words only (for the moderation check)."""
    texts = [str(m.content) for m in state.get("messages", []) if isinstance(m, HumanMessage)]
    return "\n".join(texts[-last:])


def answers_text(questions: list[dict[str, Any]], answers: dict[str, str]) -> str:
    """'Question - answer' lines, using the option label the user tapped when there is one."""
    lines = []
    for question in questions:
        value = answers.get(question["id"])
        if value is None:
            continue
        labels = {o["value"]: o["label"] for o in question.get("options", [])}
        lines.append(f"{question['text']} - {labels.get(value, value)}")
    return "\n".join(lines)
