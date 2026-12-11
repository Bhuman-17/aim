"""
photo_query.py — Which plan steps are "day cards" (an itinerary's "Day 2: Old Dubai and the souks"),
and the photo search words for each: the trip's place plus what the day is about.

Called by: services/plan_service.py (build_preview)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_photo_query.py
"""

from __future__ import annotations

import re

MAX_DAY_PHOTOS = 6  # Unsplash's demo key allows 50 searches an hour; a week's trip uses at most 6
_DAY = re.compile(r"^\s*day\s*\d+\s*(?:[:\-–—.,)]\s*|\s+)", re.I)
_FILLER = re.compile(
    r"\b(?:arrive|arrival|depart|departure|check[- ]?in|check[- ]?out|travel|day|and|the)\b", re.I
)


def day_photo_query(place: str, title: str) -> str | None:
    """The search words for a day step, or None when the step isn't a day ("Book flights")."""
    match = _DAY.match(title)
    if not match:
        return None
    about = _FILLER.sub(" ", title[match.end() :])
    about = " ".join(re.sub(r"[^\w\s'-]", " ", about).split()[:5])
    words = " ".join(f"{place} {about}".split())
    return words or None
