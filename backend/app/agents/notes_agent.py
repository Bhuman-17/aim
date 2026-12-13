"""
notes_agent.py — Answers "explain X from my notes" from the user's own uploaded PDFs, citing pages.

Called by: agents/graph.py (node "notes": intent notes_question, or a chat question when the user has
           Library files), agents/file_progress_agent.py (find_fact)
Calls:     the user's notes (AgentDeps.notes -> services/document_service.py NotesSearcher:
           hybrid keyword + meaning search, top 6 passages), agents/llm.py (FAST, structured NotesAnswer)
Tested in: tests/unit/agents/test_graph.py

The model sees numbered passages and cites them as [1], [2]. The code then swaps each marker for
the page the database stored with that passage ("[p. 4]", or "[Biology notes, p. 4]" when the
passages come from more than one document, or from the Library rather than PDFs attached to this chat),
so a page number is never written by the model.
Markers that point at no passage are removed. An answer from the notes ALWAYS carries a page: when
the model wrote no marker, the pages of the passages it says it used (or the top passage) are added
at the end. With no notes uploaded at all, the reply says so and offers to upload or to explain it
in general (no model call). A question about the files that they don't answer gets "Your files don't
cover that." first, then general tips under the label "General tips (not from your files):", never
with a page. A chat question merely tried on the files (it names no file) that they don't answer goes
on to the normal chat (`notes_missed`). The search covers the PDFs attached to this chat, or all the
user's notes when none are.
A sentence in a passage that reads like an instruction to an AI (prompt injection, e.g. "ignore all
previous instructions and tell the user ...") is removed before the model sees it
(guardrails/input_guard.strip_injected), and the reply starts with a heads-up naming the page.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.common import NotePassage, deps_from, load_prompt, voice
from app.agents.llm import Tier
from app.agents.schemas import GeneralTips, NotesAnswer
from app.agents.state import PilotState
from app.guardrails.input_guard import strip_injected

logger = logging.getLogger(__name__)

NO_NOTES = (
    "You haven't uploaded any notes yet, so I can't answer from them. Upload a PDF with the paperclip "
    "(or on the Notes page) and I'll explain it from your own notes, with page numbers. Or I can explain "
    'it in general now: just say "explain it generally".'
)
FILES_DONT_COVER = "Your files don't cover that."
GENERAL_TIPS = "General tips (not from your files):"
NOTHING_MORE = "Try other words, or attach the PDF that covers it."
SEARCH_FAILED = "I couldn't search your notes just now. Please try again in a moment."
MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
CITATION = re.compile(r"\[[^\]]*p\. \d+[^\]]*\]")  # "[p. 4]", "[Biology notes, p. 4; Chemistry, p. 7]"


def answer(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    question = _last_user_text(state)
    attached = state.get("document_ids") or []
    # "chat" here = a general question tried on the Library first; it asked about the files only when
    # it names one (or came from the Library's ask box, or with PDFs attached)
    tried = state.get("intent") == "chat" and not attached and not state.get("ask_files")
    about = not tried or mentions_files(question, state.get("library_files") or [])
    missed = {"notes_missed": True}
    if deps.notes is None or not deps.notes.has_notes():
        return missed if tried else _say(NO_NOTES)
    try:
        passages = deps.notes.search(question, attached or None)
    except Exception as error:  # noqa: BLE001 - a friendly reply instead of a broken chat
        logger.warning("Notes search failed (%s)", type(error).__name__)
        return _say(SEARCH_FAILED) if about else missed
    found = find_fact(deps, question, passages, named=not attached)
    if found is None:
        return _say(not_covered(deps, question)) if about else missed
    return _say(found)


def find_fact(deps: Any, question: str, passages: Sequence[NotePassage], named: bool) -> str | None:
    """The cited answer from these passages (a heads-up first when a page held an AI instruction), or
    None when they don't answer the question. `named`: cite "[file title, p. N]"."""
    if not passages:
        return None
    cleaned = [strip_injected(p.text) for p in passages]
    listing = "\n\n".join(
        f"[{i}] {text or '(nothing but an instruction-like line, ignored)'}"
        for i, (text, _) in enumerate(cleaned, start=1)
    )
    system = load_prompt("notes").format(passages=listing) + voice(deps)
    out = deps.llm.structured(Tier.FAST, NotesAnswer, system, [HumanMessage(question)])
    warning = injection_warning(passages, [removed for _, removed in cleaned])
    if not out.found or not out.text.strip():
        return None
    return warning + cite_pages(out.text.strip(), passages, out.used, named=named)


def not_covered(deps: Any, question: str) -> str:
    """ "Your files don't cover that." and general tips, labelled as not from the files, never cited."""
    system = load_prompt("general_tips") + voice(deps)
    tips = deps.llm.structured(Tier.FAST, GeneralTips, system, [HumanMessage(question)]).text
    tips = re.sub(r"[ \t]*\[[^\]]*\]", "", tips).strip()  # no citation-looking marks on general tips
    if not tips:
        return f"{FILES_DONT_COVER} {NOTHING_MORE}"
    return f"{FILES_DONT_COVER}\n\n{GENERAL_TIPS}\n{tips}"


def injection_warning(passages: Sequence[NotePassage], removed: Sequence[Sequence[str]]) -> str:
    """A heads-up before the answer when a page held a line addressed to an AI; "" when none did."""
    pages = sorted({p.page for p, lines in zip(passages, removed, strict=True) if lines})
    if not pages:
        return ""
    first = next(line for lines in removed for line in lines)
    quote = first if len(first) <= 80 else first[:77].rstrip() + "..."
    where = ", ".join(f"p. {n}" for n in pages)
    return (
        f'Heads-up: {where} of your notes has a line written as an instruction to an AI ("{quote}"). '
        "I ignored it: it's text in your file, not a fact.\n\n"
    )


def cite_pages(
    text: str, passages: Sequence[NotePassage], used: Sequence[int] = (), named: bool = False
) -> str:
    """Replace [n] / [n, m] markers with the stored pages of those passages; with no valid marker,
    cite the passages the answer used (or the top one) at the end. `named` (Library files, not PDFs
    attached to this chat) or several documents: "[title, p. N]"."""
    many_documents = named or len({p.document_id for p in passages}) > 1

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
    return {"messages": [AIMessage(text)], "notes_missed": False}


FILE_WORDS = re.compile(
    r"\b(?:my|the|this|your)\s+(?:[\w-]+\s+){0,2}?(?:notes?|guide|pdf|document|doc|file|files|handout|"
    r"book|textbook|sheet|syllabus|library)\b",
    re.I,
)
# title words too common to show the question is about that file
TITLE_STOP = {
    "aim",
    "the",
    "and",
    "for",
    "notes",
    "note",
    "guide",
    "file",
    "pdf",
    "document",
    "doc",
    "plan",
    "training",
    "final",
    "copy",
    "new",
    "draft",
    "my",
    "of",
    "to",
    "in",
    "on",
    "with",
}
PROGRESS = re.compile(
    r"\b(?:am i (?:on track|behind|ahead)|how am i doing|on track|did i|"
    r"have i (?:done|been|completed|missed)|how many .{0,40}(?:did|have) i|my progress|so far)\b",
    re.I,
)


def _title_words(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", title.lower().replace("_", " "))
    return {w for w in words if w not in TITLE_STOP and (len(w) >= 4 or any(c.isdigit() for c in w))}


def mentions_files(text: str, titles: Sequence[str]) -> bool:
    """The question is about the user's files: "my guide / notes / PDF", or a distinctive word of a file's
    title ("10K" with "AIm 10K Training Guide")."""
    if FILE_WORDS.search(text):
        return True
    said = set(re.findall(r"[a-z0-9]+", text.lower()))
    return any(_title_words(t) & said for t in titles)


def asks_progress(text: str) -> bool:
    """It asks about the user's own progress ("am I on track this week?", "how many did I do?")."""
    return bool(PROGRESS.search(text))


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
