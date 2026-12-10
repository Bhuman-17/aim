"""
memory_rules.py — What the Memory Keeper may save: clean keys, short values, and NO health details
unless the user explicitly asked AIm to remember them.

Called by: services/memory_service.py
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_memory_rules.py

The model proposes facts; these rules decide. A fact is health-related when the model labels it
'health' OR its text mentions a health word (so a mislabelled "diabetic" is still caught). Such a
fact is kept only when the user's own message asks to remember/save/note it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CATEGORIES = ("home", "schedule", "preference", "people", "work_study", "health", "other")
MAX_VALUE = 300
MAX_FACTS = 60  # per user; the oldest chat-learned facts make room for new ones

HEALTH_WORDS = re.compile(
    r"\b(diabet\w*|insulin|blood pressure|bp|hypertension|asthma|allerg\w*|pregnan\w*|medicat\w*|"
    r"medicine|pills?|tablets?|therapy|therapist|depress\w*|anxiety|adhd|autis\w*|bipolar|"
    r"disorder|injur\w*|surgery|cancer|thyroid|pcos|pcod|migraine|disease|illness|sick|"
    r"knee|back pain|heart|cholesterol|disabilit\w*|wheelchair|period|menstrua\w*|hiv|"
    r"eating disorder|anorex\w*|bulimi\w*|weight loss drug|steroid\w*|mental health|diagnos\w*)\b",
    re.IGNORECASE,
)
EXPLICIT_ASK = re.compile(
    r"\b(remember|save|note|keep in mind|store|don't forget|do not forget)\b", re.IGNORECASE
)
KEY_CLEAN = re.compile(r"[^a-z0-9_]+")


@dataclass(frozen=True)
class FactProposal:
    key: str
    value: str
    category: str


def clean_key(key: str) -> str | None:
    """'Home City' -> 'home_city'; None when nothing usable is left."""
    text = KEY_CLEAN.sub("_", key.strip().lower()).strip("_")[:40]
    if not text or not text[0].isalpha():
        return None
    return text


def is_health(fact: FactProposal) -> bool:
    return fact.category == "health" or bool(HEALTH_WORDS.search(f"{fact.key} {fact.value}"))


def asked_to_remember(message: str) -> bool:
    return bool(EXPLICIT_ASK.search(message))


def accept(fact: FactProposal, message: str) -> FactProposal | None:
    """The fact as it may be stored, or None when it must not be."""
    key = clean_key(fact.key)
    value = " ".join(fact.value.split())[:MAX_VALUE]
    if key is None or not value:
        return None
    category = fact.category if fact.category in CATEGORIES else "other"
    proposal = FactProposal(key, value, category)
    if is_health(proposal):
        if not asked_to_remember(message):
            return None
        return FactProposal(key, value, "health")
    return proposal


# Saved fact -> the planning fact it answers (a saved home city is where trips start).
MEMORY_ANSWERS = {"home_city": "origin"}
ORIGIN_KEYS = ("origin", "departure_city", "from_city", "from")
DEPARTURE_QUESTION = re.compile(
    r"\b(depart\w*|leaving from|travel(l?ing)? from|flying from|starting (city|point|from)|"
    r"which city .*\bfrom\b|where .*\b(from|start)\b|origin)\b",
    re.IGNORECASE,
)


def remembered_facts(memory: dict[str, str], extracted: dict[str, str]) -> dict[str, str]:
    """Planning facts that saved memory answers, unless the user already said otherwise."""
    out: dict[str, str] = {}
    for saved, target in MEMORY_ANSWERS.items():
        value = memory.get(saved)
        if not value:
            continue
        if target == "origin" and any(extracted.get(k) for k in ORIGIN_KEYS):
            continue
        out[target] = value
    return out


def already_known(question: str, extracted: dict[str, str]) -> bool:
    """A model question asking for something we already have (today: the departure city)."""
    has_origin = any(extracted.get(k) for k in ORIGIN_KEYS)
    return has_origin and bool(DEPARTURE_QUESTION.search(question))
