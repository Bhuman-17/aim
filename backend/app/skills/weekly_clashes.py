"""
weekly_clashes.py — Finds a weekly commitment the user mentioned ("my mock test series is every
Saturday") that falls inside the plan's fixed dates (a Goa trip 20-25 Jan -> Sat 23 Jan).

Called by: agents/curriculum_agent.py (plan_extras: the draft's "clashes"), shown on the plan card by
           services/plan_service.py (feasibility reasons)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_weekly_clashes.py

Only the facts the user gave are read (the Clarifier's extracted values and answers); the dates are
computed here, never by the model.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date, timedelta

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
EVERY = re.compile(r"\b(?:every|each|on)\s+(" + "|".join(WEEKDAYS) + r")s?\b", re.I)
WEEKLY_PLURAL = re.compile(r"\b(" + "|".join(WEEKDAYS) + r")s\b", re.I)  # "on Saturdays"
MAX_SPAN_DAYS = 60  # only short, fixed-date plans (a trip, an event week)


def weekly_clashes(facts: Mapping[str, str], start: date | None, end: date | None) -> list[str]:
    """One sentence per mentioned weekly commitment that falls between start and end (inclusive)."""
    if start is None:
        return []
    end = end or start
    if end < start or (end - start).days > MAX_SPAN_DAYS:
        return []
    out: list[str] = []
    for key, value in facts.items():
        text = f"{value}"
        match = EVERY.search(text) or WEEKLY_PLURAL.search(text)
        if not match:
            continue
        weekday = WEEKDAYS.index(match.group(1).lower())
        days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
        hits = [d for d in days if d.weekday() == weekday]
        if not hits:
            continue
        what = _label(key, text)
        when = ", ".join(f"{d:%a} {d.day} {d:%b}" for d in hits)
        sentence = (
            f"Clash: {what} is every {WEEKDAYS[weekday].title()}, and {when} falls in these dates. "
            "Options: move it, do it online from there, or shift the dates."
        )
        if sentence not in out:
            out.append(sentence)
    return out


def _label(key: str, text: str) -> str:
    words = key.replace("_", " ").strip()
    if words and words not in ("constraint", "constraints", "fixed events", "commitment", "commitments"):
        return f"your {words}"
    short = EVERY.split(text)[0].strip(" ,.;:") or "a weekly commitment"
    return short if len(short) <= 60 else "a weekly commitment"
