"""
assumptions.py — The "I assumed…" chips shown with the clarifier's questions: what AIm took from the
user's saved memory or from the playbook's fixed defaults instead of asking, each one editable.

Called by: agents/clarifier_agent.py (clarify builds them, ask_questions applies an edited one)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_assumptions.py

Only facts that change the plan are shown, never health or other sensitive memory. An edited chip comes
back as the answer id "assumed_<key>"; the new value replaces the assumption (and the fixed answer, for
weeks / sessions per week). Values are the user's own words or the playbook's fixed table, never the model's.
"""

from __future__ import annotations

from typing import Any

PREFIX = "assumed_"

# memory key -> (planning fact it fills, chip label). Health and money details are never shown as chips.
MEMORY_CHIPS: dict[str, tuple[str, str]] = {
    "home_city": ("origin", "Starting from"),
    "diet": ("diet", "Food"),
    "food_preference": ("diet", "Food"),
    "travel_style": ("travel_style", "Travel style"),
    "preferred_time": ("time_of_day", "Best time of day"),
    "party": ("party", "Who's going"),
}

DEFAULT_LABELS = {
    "weeks": "Plan length (weeks)",
    "sessions_per_week": "Sessions a week",
    "level": "Level",
    "fixed_date": "Date (from the month you said)",
    "deadline": "Deadline (from the month or festival you said)",
}

FIXED_ANSWER_KEYS = set(DEFAULT_LABELS)
MAX_CHIPS = 4


def build(
    memory: dict[str, str],
    extracted_from_message: dict[str, str],
    defaults_used: dict[str, str],
) -> list[dict[str, Any]]:
    """Chips for memory facts the message didn't already say, then playbook defaults that were used."""
    chips: list[dict[str, Any]] = []
    seen: set[str] = set()
    for key, (fact, label) in MEMORY_CHIPS.items():
        value = (memory.get(key) or "").strip()
        if not value or fact in seen or (extracted_from_message.get(fact) or "").strip():
            continue
        seen.add(fact)
        chips.append({"key": fact, "label": label, "value": value[:60], "source": "memory"})
    for key, value in defaults_used.items():
        if key in seen or key not in DEFAULT_LABELS:
            continue
        seen.add(key)
        chips.append({"key": key, "label": DEFAULT_LABELS[key], "value": str(value), "source": "default"})
    return chips[:MAX_CHIPS]


def edits(given: dict[str, Any], chips: list[dict[str, Any]]) -> dict[str, str]:
    """The chips the user changed: {fact key: new value} (unknown keys and blanks are ignored)."""
    known = {c["key"] for c in chips}
    out: dict[str, str] = {}
    for answer_id, value in given.items():
        if not answer_id.startswith(PREFIX):
            continue
        key = answer_id[len(PREFIX) :]
        text = str(value).strip()[:120]
        if key in known and text:
            out[key] = text
    return out
