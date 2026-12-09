"""
notes_agent.py — Answers "explain X from my notes" from the user's own uploaded PDFs, citing pages.

Called by: agents/graph.py (node "notes", intent notes_question)
Calls:     the user's notes (AgentDeps.notes -> services/document_service.py NotesSearcher:
           hybrid keyword + meaning search, top 6 passages), agents/llm.py (FAST, structured NotesAnswer)
Tested in: tests/unit/agents/test_graph.py

The model sees numbered passages and cites them as [1], [2]. The code then swaps each marker for
the page the database stored with that passage ("[p. 4]", or "[Biology notes, p. 4]" when the
passages come from more than one document), so a page number is never written by the model.
Markers that point at no passage are removed. An answer from the notes ALWAYS carries a page: when
the model wrote no marker, the pages of the passages it says it used (or the top passage) are added
at the end. With no notes uploaded at all, the reply says so and offers to upload or to explain it
in general; with notes but no matching passage, it says that. Neither needs a model call.
The search covers the PDFs attached to this chat, or all the user's notes when none are.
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

NO_NOTES = (
    "You haven't uploaded any notes yet, so I can't answer from them. Upload a PDF with the paperclip "
    "(or on the Notes page) and I'll explain it from your own notes, with page numbers. Or I can explain "
    'it in general now: just say "explain it generally".'
)
NOT_FOUND = "I couldn't find that in your notes. Try other words, or attach the PDF that covers it."
SEARCH_FAILED = "I couldn't search your notes just now. Please try again in a moment."
MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def answer(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    question = _last_user_text(state)
    if deps.notes is None or not deps.notes.has_notes():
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
    return _say(cite_pages(out.text.strip(), passages, out.used))


def cite_pages(text: str, passages: Sequence[NotePassage], used: Sequence[int] = ()) -> str:
    """Replace [n] / [n, m] markers with the stored pages of those passages; with no valid marker,
    cite the passages the answer used (or the top one) at the end."""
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
    cited = re.sub(r" +([.,;:!?])", r"\1", re.sub(r"  +", " ", cited)).strip()
    if passages and "p. " not in cited:
        picked = [n for n in used if 1 <= n <= len(passages)] or [1]
        labels = list(dict.fromkeys(found for n in picked if (found := label(n))))
        cited = f"{cited} [{'; '.join(labels)}]"
    return cited


def _say(text: str) -> dict[str, Any]:
    return {"messages": [AIMessage(text)]}


QUESTION_START = re.compile(
    r"^\s*(what|why|how|when|where|which|who|explain|define|describe|summari[sz]e|compare|list|is|are|"
    r"does|do|can)\b",
    re.I,
)


def is_question(text: str) -> bool:
    """A question about something (asked with PDFs attached, it is answered from them)."""
    return text.strip().endswith("?") or bool(QUESTION_START.match(text))


def last_user_text(state: PilotState) -> str:
    return _last_user_text(state)


def _last_user_text(state: PilotState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""
