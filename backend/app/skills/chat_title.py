"""
chat_title.py — A short, tidy title for a conversation: sentence case, at most 40 characters.

  from_message("i want to plan a FAMILY trip to Dubai!!") -> "I want to plan a family trip to Dubai"
  from_plan("Dubai Family Trip", start=25 Dec, end=31 Dec, user_text=...) -> "Dubai family trip, 25–31 Dec"

Words the user wrote with a capital (Dubai, Priya), all-caps words (GATE, AWS) and words with digits
(5K, Q3) keep their case; everything else after the first word is lower-cased. Dates come from the
facts the user gave (start_date / end_date / deadline), never from the model.

Called by: services/chat_history_service.py
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_chat_title.py
"""

from __future__ import annotations

import re
from datetime import date

MAX_TITLE = 40
FALLBACK = "New chat"
_WORD = re.compile(r"\S+")
_SPACES = re.compile(r"\s+")
_TRAILING = re.compile(r"[\s.,;:!?\-–—]+$")
_CAP_WORD = re.compile(r"\b([A-Z][\w'’-]*)")


def proper_words(user_text: str) -> set[str]:
    """Words the user capitalised anywhere but the start of a sentence (names, places)."""
    keep: set[str] = set()
    for sentence in re.split(r"[.!?\n]+", user_text):
        words = sentence.split()
        for word in words[1:]:
            core = word.strip("\"'()[],;:")
            if core[:1].isupper():
                keep.add(core.lower())
    return keep


def sentence_case(text: str, keep: set[str] | None = None) -> str:
    keep = keep or set()
    out: list[str] = []
    for i, match in enumerate(_WORD.finditer(_SPACES.sub(" ", text).strip())):
        word = match.group(0)
        core = word.strip("\"'()[],;:!?.")
        if (core.isupper() and len(core) > 1) or any(ch.isdigit() for ch in core) or core.lower() in keep:
            out.append(word)
        elif i == 0:
            out.append(word[:1].upper() + word[1:].lower())
        else:
            out.append(word.lower())
    return " ".join(out)


def _fit(text: str, room: int) -> str:
    """Cut at a word boundary to fit `room` characters, with "…" when something was cut."""
    text = _TRAILING.sub("", text)
    if len(text) <= room:
        return text
    cut = text[: room - 1]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return _TRAILING.sub("", cut) + "…"


def date_range(start: date | None, end: date | None) -> str:
    """'25–31 Dec', '28 Dec – 3 Jan', '25 Dec', or '' (same year assumed for display)."""
    if start is None:
        return f"by {end.day} {end:%b}" if end else ""
    if end is None or end == start:
        return f"{start.day} {start:%b}"
    if end < start:
        return f"{start.day} {start:%b}"
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day}–{end.day} {end:%b}"
    return f"{start.day} {start:%b} – {end.day} {end:%b}"


def from_message(message: str) -> str:
    text = _SPACES.sub(" ", message).strip()
    if not text:
        return FALLBACK
    title = _fit(sentence_case(text, proper_words(text)), MAX_TITLE)
    return title or FALLBACK


def from_plan(
    goal_title: str, start: date | None = None, end: date | None = None, user_text: str = ""
) -> str:
    base = sentence_case(goal_title, proper_words(user_text))  # the model's Title Case is not a name
    if not base:
        return FALLBACK
    dates = date_range(start, end)
    if not dates:
        return _fit(base, MAX_TITLE)
    suffix = f", {dates}"
    room = MAX_TITLE - len(suffix)
    if room < 12:  # too little room for words: drop the dates instead
        return _fit(base, MAX_TITLE)
    return _fit(base, room) + suffix


def clean_user_title(title: str) -> str | None:
    """A rename typed by the user: trimmed, ≤ 80 characters (their words, their case), or None."""
    text = _SPACES.sub(" ", title).strip()
    return text[:80] if text else None


def parse_day(value: object) -> date | None:
    """'2026-12-25' (or a longer ISO string) -> date; anything else -> None."""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None
