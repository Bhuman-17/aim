"""
fake_llm.py — A scripted stand-in for agents/llm.py's OpenAIGateway, so tests never call OpenAI.

Script answers per output schema: FakeLlm({"SafetyVerdict": [v1, v2], "RouterDecision": fn, ...}).
A list is used in order (the last item repeats); a function gets (system, messages) and returns the
answer. Every call is recorded in .calls as (schema name, trace flag).
FakeNotes stands in for the notes search over the user's PDFs.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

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

    def structured(
        self, tier: Tier, schema: type, system: str, messages: list[Any], trace: bool = True
    ) -> Any:
        name = schema.__name__
        self.calls.append((name, trace))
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

    def search(self, query: str, max_results: int = 6) -> list[SearchResult]:
        self.queries.append(query)
        return self.results[:max_results]


@dataclass(frozen=True)
class FakePassage:
    document_id: str
    document_title: str
    page: int
    text: str


class FakeNotes:
    """A stand-in for services/document_service.py NotesSearcher: fixed passages, calls recorded."""

    def __init__(self, passages: list[FakePassage] | None = None) -> None:
        self.passages = passages if passages is not None else []
        self.calls: list[tuple[str, list[str] | None]] = []

    def search(self, question: str, document_ids: list[str] | None = None) -> list[FakePassage]:
        self.calls.append((question, document_ids))
        return [p for p in self.passages if not document_ids or p.document_id in document_ids]
