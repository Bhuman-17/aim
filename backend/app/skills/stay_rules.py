"""
stay_rules.py — The rules for "book me a hotel" goals: when one is meant, the budget question, which
hotel names may be shown, and the link for each.

Called by: agents/clarifier_agent.py (budget question), agents/curriculum_agent.py (names, links, prompt)
Calls:     skills/link_builder.py (the trip's city and dates, Link)
Tested in: tests/unit/skills/test_stay_rules.py

AIm never invents a hotel: the model only copies names out of the search results, and `real_names` keeps
a name only when it stands word for word in a result's own title or text. The link is a Booking.com
search for that name on the user's dates; AIm gives no price, rating or availability.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

from app.skills.link_builder import BOOKING, Link, trip_facts

MAX_HOTELS = 5
MIN_HOTELS = 3  # fewer than this is not a shortlist: none is named
BUDGET_ID = "budget_per_night_inr"
BUDGET_QUESTION: dict[str, Any] = {
    "id": BUDGET_ID,
    "text": "What's your budget for the stay, per night?",
    "kind": "choice",
    "options": [
        {"label": label, "value": label}
        for label in ("Under ₹3k a night", "₹3-7k a night", "₹7-15k a night", "₹15k+ a night")
    ],
    "allow_free_text": True,
    "multi_select": False,
}

_STAY = re.compile(
    r"\b(?:hotels?|resorts?|hostels?|homestays?|guest\s?houses?|villas?|airbnb|staycation|"
    r"(?:place|somewhere|room)\s+to\s+stay|book\s+(?:a\s+)?(?:room|stay))\b",
    re.I,
)
# "Luxury Hotels in Bangalore", "Best resorts", "Hotel": a kind of place or a list, not one hotel's name
_GENERIC = {
    *("hotel", "hotels", "resort", "resorts", "luxury", "best", "top", "cheap", "budget", "star", "stay"),
    *("stays", "the", "a", "an", "in", "at", "near", "and", "of", "with", "for", "pool", "city", "5", "10"),
    *("five", "four", "boutique", "places", "spa", "india", "deals", "booking", "rooms", "room", "pools"),
}


def is_stay(texts: Iterable[str], playbooks: Iterable[str]) -> bool:
    """A travel goal that is about a place to stay ("Book a luxury hotel in Bangalore")."""
    return "travel" in set(playbooks) and any(_STAY.search(text or "") for text in texts)


def hotel_query(values: Mapping[str, str], texts: Iterable[str]) -> str | None:
    """The web search that finds real hotels, or None without a city."""
    city = trip_facts(values).destination
    if not city:
        return None
    luxury = any(re.search(r"\b(?:luxury|5[- ]?star|five[- ]star|premium)\b", text, re.I) for text in texts)
    return f"best {'luxury ' if luxury else ''}hotels in {city.strip()} names list"


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s&']", " ", text.lower().replace("’", "'")).split())


def real_names(names: Iterable[str], sources: Iterable[Mapping[str, Any]], city: str | None) -> list[str]:
    """The names that really stand in the search results, without repeats; [] when fewer than three."""
    pages = [f" {_plain(str(s.get('title') or '') + ' . ' + str(s.get('snippet') or ''))} " for s in sources]
    generic = _GENERIC | set(_plain(city or "").split())
    kept: list[str] = []
    for raw in names:
        name = " ".join(str(raw).split()).strip(" .,-")
        plain = _plain(name)
        if not 4 <= len(name) <= 60 or all(word in generic for word in plain.split()):
            continue
        if not any(f" {plain} " in page for page in pages):
            continue
        if any(plain in _plain(k) or _plain(k) in plain for k in kept):
            continue
        kept.append(name)
    return kept[:MAX_HOTELS] if len(kept) >= MIN_HOTELS else []


def hotel_name_links(names: Iterable[str], values: Mapping[str, str]) -> list[Link]:
    """One Booking.com search per hotel, on the user's dates when they are known."""
    trip = trip_facts(values)
    city = (trip.destination or "").strip()
    links = []
    for name in names:
        params = {"ss": f"{name}, {city}" if city and city.lower() not in name.lower() else name}
        if trip.start:
            end = trip.end or trip.start + timedelta(days=trip.nights or 1)  # 1 night, like the city link
            if end > trip.start:
                params |= {"checkin": trip.start.isoformat(), "checkout": end.isoformat()}
        params["group_adults"] = str(trip.adults or 2)
        links.append(Link("hotel", name, f"{BOOKING}?{urlencode(params)}", "search: hotels"))
    return links


def names_rule(names: list[str]) -> str:
    """The line added to the planner's instructions for a stay."""
    if names:
        return (
            "\nReal hotels found in the search for this stay: "
            + "; ".join(names)
            + ". In the shortlist step, "
            "name these hotels and no other. Never state a price, rating or availability."
        )
    return "\nNo checked hotel names were found: name no hotel at all; point to the booking link instead."
