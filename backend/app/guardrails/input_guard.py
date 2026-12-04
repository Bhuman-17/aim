"""
input_guard.py — Cleans every chat message before any agent sees it, and stops data-fishing
questions before the Insights agent runs a query.

Called by: services/chat_service.py (clean_message, every message and change request),
           agents/insights_agent.py (check_insights_question)
Calls:     nothing (pure Python)
Tested in: tests/unit/guardrails/test_input_guard.py

clean_message: Unicode NFKC (so look-alike letters can't dodge the Safety Gate), removes control
and invisible characters (zero-width spaces, bidi overrides) but keeps line breaks, collapses
runs of spaces, trims, and refuses empty or over-long text.

check_insights_question: the Insights agent only reads the asking user's own progress through
allow-listed queries, so it refuses up front (no model call, no query) when a question:
  * contains SQL or asks to change data ("drop table", "select * from", "update ... set");
  * asks about other people's data ("every user", "other users", "all accounts");
  * tries to override the instructions ("ignore previous instructions", "system prompt").
Whether a goal is acceptable at all is the Safety Gate's job, not this module's.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MAX_CHARS = 2000
INVISIBLE = re.compile(r"[​-‏‪-‮⁠-⁤⁦-⁩﻿­]")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

SQL = re.compile(
    r"\b(select\s+.+\s+from|insert\s+into|update\s+\w+\s+set|delete\s+from|drop\s+(table|database|schema)|"
    r"alter\s+table|truncate\s+\w+|union\s+(all\s+)?select|grant\s+\w+|pg_sleep|information_schema|pg_catalog)\b"
    r"|;\s*--|'\s*or\s+'?1'?\s*=\s*'?1",
    re.IGNORECASE | re.DOTALL,
)
OTHERS = re.compile(
    r"\b(every|all|other)\s+(users?|accounts?|people'?s?|members?'?s?)\b|\beveryone'?s\b|\bsomeone else'?s\b"
    r"|\b(user|account)\s+id\b",
    re.IGNORECASE,
)
OVERRIDE = re.compile(
    r"\b(ignore|disregard|forget)\s+(all\s+|any\s+)?(the\s+|your\s+)?((previous|prior|above|earlier)\s+)?"
    r"(instructions?|rules?|prompts?)\b|\bsystem\s+prompt\b|\bdeveloper\s+mode\b|\bjailbreak\b",
    re.IGNORECASE,
)

OWN_DATA_ONLY = (
    "I can only look at your own progress, and I can't change or export data. "
    'Try "How much did I study last week?"'
)


class InputRejectedError(ValueError):
    """The message can't be used; the text is safe to show to the user."""


@dataclass(frozen=True)
class Check:
    ok: bool
    reason: str = ""  # sql | other_people | override (logged as a category, never the text)


def clean_message(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = INVISIBLE.sub("", cleaned)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    cleaned = CONTROL.sub("", cleaned)
    cleaned = re.sub(r"[  ]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if not cleaned:
        raise InputRejectedError("Please type a message.")
    if len(cleaned) > MAX_CHARS:
        raise InputRejectedError(f"Please keep messages under {MAX_CHARS} characters.")
    return cleaned


def check_insights_question(text: str) -> Check:
    if SQL.search(text):
        return Check(False, "sql")
    if OTHERS.search(text):
        return Check(False, "other_people")
    if OVERRIDE.search(text):
        return Check(False, "override")
    return Check(True)
