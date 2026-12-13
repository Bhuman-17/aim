"""
fake_llm.py — A scripted stand-in for agents/llm.py's OpenAIGateway, so tests never call OpenAI.

Script answers per output schema: FakeLlm({"SafetyVerdict": [v1, v2], "RouterDecision": fn, ...}).
A list is used in order (the last item repeats); a function gets (system, messages) and returns the
answer. Every call is recorded in .calls as (schema name, trace flag) and its text in .prompts.
FakeNotes and FakeInsights stand in for the notes search and the progress queries.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.agents.common import AreaSessions
from app.agents.llm import ModerationResult, Tier
from app.integrations.web_search import SearchResult


class FakeLlm:
    def __init__(
        self,
        script: dict[str, Any],
        moderation: Callable[[str], ModerationResult] | None = None,
    ) -> None:
        self.script = {name: (list(v) if isinstance(v, list) else v) for name, v in script.items()}
        self.moderation = moderation or (lambda _text: ModerationResult(flagged=False))
        self.calls: list[tuple[str, bool]] = []
        self.prompts: list[tuple[str, str]] = []  # (schema name, system + messages as text)

    def structured(
        self, tier: Tier, schema: type, system: str, messages: list[Any], trace: bool = True
    ) -> Any:
        name = schema.__name__
        self.calls.append((name, trace))
        text = "\n".join([system, *(str(getattr(m, "content", m)) for m in messages)])
        self.prompts.append((name, text))
        if name not in self.script:
            raise AssertionError(f"FakeLlm has no scripted answer for {name}")
        entry = self.script[name]
        if callable(entry):
            return entry(system, messages)
        return entry.pop(0) if len(entry) > 1 else entry[0]

    def moderate(self, text: str) -> ModerationResult:
        return self.moderation(text)

    def count(self, name: str) -> int:
        return sum(1 for called, _ in self.calls if called == name)

    def last_prompt(self, name: str) -> str:
        """The full text (system prompt + messages) of the latest call for this schema."""
        return next(text for called, text in reversed(self.prompts) if called == name)


class FakeSearch:
    def __init__(self, results: list[SearchResult] | None = None) -> None:
        self.results = (
            results
            if results is not None
            else [
                SearchResult("Official syllabus", "https://example.org/syllabus", "What to study"),
                SearchResult("Study guide", "https://example.org/guide", "How to prepare"),
            ]
        )
        self.queries: list[str] = []
        self.domains: list[tuple[str, ...]] = []
        # (query, domains) in one append: research() searches in parallel threads, so the two lists
        # above may be in any order and need not line up; compare `calls` as a dict, not by position.
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def search(self, query: str, max_results: int = 6, domains: tuple[str, ...] = ()) -> list[SearchResult]:
        self.calls.append((query, domains))
        self.queries.append(query)
        self.domains.append(domains)
        return self.results[:max_results]


@dataclass(frozen=True)
class FakePassage:
    document_id: str
    document_title: str
    page: int
    text: str


class FakeNotes:
    """A stand-in for services/document_service.py NotesSearcher: fixed passages, calls recorded."""

    def __init__(
        self, passages: list[FakePassage] | None = None, has: bool | None = None, found: bool = True
    ) -> None:
        self.passages = passages if passages is not None else []
        self.has = has  # the user has notes (default: when there are passages)
        self.found = found  # False: the files exist but the search finds nothing for this question
        self.calls: list[tuple[str, list[str] | None]] = []

    def search(self, question: str, document_ids: list[str] | None = None) -> list[FakePassage]:
        self.calls.append((question, document_ids))
        if not self.found:
            return []
        return [p for p in self.passages if not document_ids or p.document_id in document_ids]

    def has_notes(self) -> bool:
        return bool(self.passages) if self.has is None else self.has

    def titles(self) -> list[str]:
        titles = list(dict.fromkeys(p.document_title for p in self.passages))
        return titles or (["My notes"] if self.has else [])


@dataclass(frozen=True)
class FakeFacts:
    period_label: str
    lines: list[str]


class FakeInsights:
    """A stand-in for services/insights_service.py InsightsRunner: fixed facts, calls recorded."""

    def __init__(
        self,
        lines: list[str] | None = None,
        period_label: str = "last week",
        areas: list[AreaSessions] | None = None,
    ) -> None:
        self.lines = (
            lines if lines is not None else ["Time done: 3 h 20 min of 5 h booked", "Sessions done: 4 of 6"]
        )
        self.period_label = period_label
        self.areas = areas if areas is not None else []  # what "sessions_by_area" counted, per area
        self.calls: list[tuple[str, str]] = []

    def describe(self) -> list[tuple[str, str]]:
        return [("time_done", "How much time I worked"), ("time_by_goal", "Per goal")]

    def run(self, query: str, period: str) -> FakeFacts:
        self.calls.append((query, period))
        return FakeFacts(self.period_label, list(self.lines))

    def area_sessions(self, period: str) -> list[AreaSessions]:
        self.calls.append(("sessions_by_area", period))
        return list(self.areas)
