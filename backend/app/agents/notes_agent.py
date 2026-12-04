"""
notes_agent.py — Answers "explain X from my notes" from the user's own uploaded PDFs, citing pages.

Called by: agents/graph.py (node "notes", intent notes_question)
Calls:     the user's notes (AgentDeps.notes -> services/document_service.py NotesSearcher:
           hybrid keyword + meaning search, top 6 passages), agents/llm.py (FAST, structured NotesAnswer)
Tested in: tests/unit/agents/test_graph.py

The model sees numbered passages and cites them as [1], [2]. The code then swaps each marker for
the page the database stored with that passage ("[p. 4]", or "[Biology notes, p. 4]" when the
passages come from more than one document), so a page number is never written by the model.
Markers that point at no passage are removed. With no passages, the reply says so without a
model call. The search covers the PDFs attached to this chat, or all the user's notes when none are.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.common import NotePassage, deps_from, load_prompt
from app.agents.llm import Tier
from app.agents.schemas import NotesAnswer
from app.agents.state import PilotState

logger = logging.getLogger(__name__)

NO_NOTES = "You haven't uploaded any notes yet. Attach a PDF with the paperclip and ask me again."
NOT_FOUND = "I couldn't find that in your notes. Try other words, or attach the PDF that covers it."
SEARCH_FAILED = "I couldn't search your notes just now. Please try again in a moment."
MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def answer(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    question = _last_user_text(state)
    if deps.notes is None:
        return _say(NO_NOTES)
    try:
        passages = deps.notes.search(question, state.get("document_ids") or None)
    except Exception as error:  # noqa: BLE001 - a friendly reply instead of a broken chat
        logger.warning("Notes search failed (%s)", type(error).__name__)
        return _say(SEARCH_FAILED)
    if not passages:
        return _say(NOT_FOUND)

    listing = "\n\n".join(f"[{i}] {p.text}" for i, p in enumerate(passages, start=1))
    system = load_prompt("notes").format(passages=listing)
    out = deps.llm.structured(Tier.FAST, NotesAnswer, system, [HumanMessage(question)])
    if not out.found:
        return _say(NOT_FOUND)
    return _say(cite_pages(out.text.strip(), passages))


def cite_pages(text: str, passages: Sequence[NotePassage]) -> str:
    """Replace [n] / [n, m] markers with the stored pages of those passages."""
    many_documents = len({p.document_id for p in passages}) > 1

    def label(n: int) -> str | None:
        if not 1 <= n <= len(passages):
            return None
        p = passages[n - 1]
        return f"{p.document_title}, p. {p.page}" if many_documents else f"p. {p.page}"

    def swap(match: re.Match[str]) -> str:
        labels: list[str] = []
        for part in match.group(1).split(","):
            found = label(int(part))
            if found and found not in labels:
                labels.append(found)
        return f"[{'; '.join(labels)}]" if labels else ""

    cited = MARKER.sub(swap, text)
    return re.sub(r" +([.,;:!?])", r"\1", re.sub(r"  +", " ", cited)).strip()


def _say(text: str) -> dict[str, Any]:
    return {"messages": [AIMessage(text)]}


def _last_user_text(state: PilotState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""
