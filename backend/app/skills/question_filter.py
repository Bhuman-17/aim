"""
question_filter.py — Decides which of the Clarifier model's questions may be asked: drops a question
whose subject the user already gave (in the extracted facts or an earlier answer), and sets the round's
question cap.

Called by: agents/clarifier_agent.py
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_question_filter.py

Each model question carries the snake_case key of the fact it would fill ("budget_inr", "weak_areas").
Keys are grouped by meaning (budget_inr, budget_inr_per_person and budget are one subject), so a
question is dropped when ANY known fact or answer falls in the same group as the question's key or id.
Dates, durations, experience level and how often are never the model's to ask: AIm's fixed questions
cover them (skills/plan_inputs.py), so a model question in those groups is always dropped.

The cap: the playbook's own max (a mixed "plan my week" or a habit gets 1), and at most 2 once the
user has already given 4 or more details. Fixed questions count towards it; what doesn't fit is asked
next round.
"""

from __future__ import annotations

import re

DEFAULT_CAP = 3
DETAILED_FACTS = 4  # this many facts given -> at most DETAILED_CAP questions
DETAILED_CAP = 2

# group -> words that mark a key as being about it (matched against the key's snake_case parts)
FACT_GROUPS: dict[str, tuple[str, ...]] = {
    "date": ("date", "deadline", "timeline", "when", "month", "season", "start", "end", "by", "exam_date"),
    "duration": ("duration", "days", "weeks", "months", "nights", "long", "left"),
    "level": ("level", "experience", "beginner", "expertise"),
    "frequency": ("frequency", "often", "sessions", "per_week", "times"),
    "budget": ("budget", "cost", "spend", "money", "inr"),
    "party": ("party", "people", "guests", "group", "travellers", "travelers", "who", "headcount", "kids"),
    "place": ("destination", "city", "cities", "place", "location", "area", "where"),
    "origin": ("origin", "from", "departure"),
    "hours": ("hours", "minutes", "time_per", "daily", "weekly"),
    "weak": ("weak", "weakest", "problem", "struggle"),
    "subjects": ("subject", "subjects", "topics", "sections"),
    "venue": ("venue",),
    "role": ("role", "job", "position"),
    "count": ("count", "number", "applications", "chapters", "pages", "amount"),
    "time_of_day": ("time_of_day", "preferred_time", "morning", "evening", "night"),
    "interests": ("interest", "interests", "likes", "must_do"),
    "pace": ("pace", "style", "rushed"),
}
# Never asked by the model: AIm's fixed questions (or the calendar) cover these.
FIXED_GROUPS = frozenset({"date", "duration", "level", "frequency", "hours"})

_PARTS = re.compile(r"[a-z]+")


def fact_groups(key: str) -> set[str]:
    """The subjects a snake_case key is about ("budget_inr_per_person" -> {"budget"})."""
    norm = key.strip().lower().replace("-", "_").replace(" ", "_")
    parts = set(_PARTS.findall(norm))
    found = set()
    for group, words in FACT_GROUPS.items():
        for word in words:
            if ("_" in word and word in norm) or word in parts:
                found.add(group)
                break
    return found


def asks_known(key: str, question_id: str, extracted: dict[str, str], answers: dict[str, str]) -> bool:
    """True when the question asks for something AIm already has, or something it must not ask."""
    asked = fact_groups(key) | fact_groups(question_id)
    if asked & FIXED_GROUPS:
        return True
    norm = {k.strip().lower() for k in (key, question_id) if k.strip()}
    known_keys = [k for k, v in {**extracted, **answers}.items() if str(v).strip()]
    if any(k.strip().lower() in norm for k in known_keys):
        return True
    known = set().union(*(fact_groups(k) for k in known_keys)) if known_keys else set()
    return bool(asked & known)


def question_cap(playbook_caps: list[int], facts_given: int) -> int:
    """How many questions one round may ask (at least 1)."""
    cap = min(playbook_caps) if playbook_caps else DEFAULT_CAP
    if facts_given >= DETAILED_FACTS:
        cap = min(cap, DETAILED_CAP)
    return max(1, cap)
