"""
trip_budget.py — A rough minimum for a trip (return travel + a budget day per person) and the kind,
honest note when the user's budget can't cover it or is tight: "₹1 won't cover 3 days in Dubai ... a
realistic minimum is roughly ₹36,000", with options, instead of pretending or refusing.

Called by: agents/curriculum_agent.py (care_extras: a "Good to know" note and a feasibility hint)
Calls:     skills/link_builder.py (is_domestic: Indian cities)
Tested in: tests/unit/skills/test_trip_budget.py

The model never writes these numbers. They are fixed, deliberately low 2026 budget-travel floors in
rupees (a hostel or budget room, local food, public transport; the cheapest usual return travel from
an Indian city), so "won't cover" is only said when the money is clearly short. Places outside the
list get no number at all. Every note says the figures are rough and points to the booking links.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.skills.link_builder import is_domestic

# region -> (cheapest usual return travel from an Indian city, a budget day: stay + food + local travel)
FLOORS_INR: dict[str, tuple[int, int]] = {
    "india": (1_000, 1_500),  # sleeper train or bus; hostel dorm or budget room
    "south_asia": (12_000, 2_500),  # Nepal, Sri Lanka, Bhutan
    "uae": (18_000, 6_000),
    "southeast_asia": (18_000, 3_000),
    "east_asia": (35_000, 7_000),
    "europe": (45_000, 9_000),
    "north_america": (75_000, 10_000),
    "oceania": (60_000, 9_000),
}
# a room night in a luxury (5-star) hotel with a pool, for two
LUXURY_NIGHT_INR = {"india": 12_000, "uae": 20_000, "southeast_asia": 12_000, "europe": 30_000}
ASSUMED_DAYS = 3
TIGHT_MARGIN = 1.3  # up to 30% above the minimum is still tight

PLACES: dict[str, str] = {
    **dict.fromkeys(("dubai", "abu dhabi", "sharjah", "uae", "united arab emirates"), "uae"),
    **dict.fromkeys(
        (
            "bangkok",
            "phuket",
            "pattaya",
            "thailand",
            "bali",
            "indonesia",
            "singapore",
            "malaysia",
            "kuala lumpur",
            "vietnam",
            "hanoi",
            "ho chi minh city",
            "cambodia",
            "philippines",
        ),
        "southeast_asia",
    ),
    **dict.fromkeys(
        ("nepal", "kathmandu", "pokhara", "sri lanka", "colombo", "bhutan", "thimphu"), "south_asia"
    ),
    **dict.fromkeys(
        ("japan", "tokyo", "kyoto", "osaka", "south korea", "seoul", "hong kong", "china"), "east_asia"
    ),
    **dict.fromkeys(
        (
            "europe",
            "paris",
            "france",
            "london",
            "uk",
            "united kingdom",
            "england",
            "scotland",
            "germany",
            "berlin",
            "munich",
            "italy",
            "rome",
            "venice",
            "milan",
            "spain",
            "barcelona",
            "madrid",
            "switzerland",
            "zurich",
            "amsterdam",
            "netherlands",
            "prague",
            "vienna",
            "greece",
            "athens",
            "portugal",
            "lisbon",
        ),
        "europe",
    ),
    **dict.fromkeys(
        ("usa", "united states", "new york", "los angeles", "san francisco", "canada", "toronto"),
        "north_america",
    ),
    **dict.fromkeys(("australia", "sydney", "melbourne", "new zealand", "auckland"), "oceania"),
}


@dataclass(frozen=True)
class TripMinimum:
    region: str
    days: int
    people: int
    travel_inr: int  # per person, return
    daily_inr: int  # per person, per day

    @property
    def per_person_inr(self) -> int:
        return self.travel_inr + self.days * self.daily_inr

    @property
    def total_inr(self) -> int:
        return self.people * self.per_person_inr


@dataclass(frozen=True)
class BudgetNote:
    label: str  # at_risk | unrealistic (the feasibility label)
    text: str


def region_of(place: str | None, country: str | None = None) -> str | None:
    """The floor-table region of a place; `country` (the clarifier's label, "India") covers a town
    the table doesn't list."""
    if is_domestic(None, country):
        return "india"
    if not place:
        return None
    text = place.strip().lower()
    if is_domestic(text) or text in {"india", "goa", "kerala", "ladakh", "kashmir", "rajasthan"}:
        return "india"
    for part in [text, *(p.strip() for p in text.replace("/", ",").split(","))]:
        if part in PLACES:
            return PLACES[part]
        if is_domestic(part):
            return "india"
    return None


def minimum(
    destination: str | None, origin: str | None, days: int, people: int, country: str | None = None
) -> TripMinimum | None:
    """The rough minimum for the trip from the fixed table, or None for a place not in it."""
    region = region_of(destination, country)
    if region is None or days < 1 or people < 1:
        return None
    travel, daily = FLOORS_INR[region]
    if region == "india" and origin and region_of(origin) == "india" and _same(origin, destination):
        travel = 0
    return TripMinimum(region, days, people, travel, daily)


def _same(a: str | None, b: str | None) -> bool:
    return bool(a and b and a.strip().lower() == b.strip().lower())


def _inr(amount: int) -> str:
    """Indian grouping: 36000 -> '36,000', 150000 -> '1,50,000'."""
    digits = str(amount)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def _round_up(amount: int, step: int = 1_000) -> int:
    return -(-amount // step) * step


def _tips(region: str) -> str:
    if region == "india":
        return (
            "To make it work: go by sleeper train or bus, stay in a hostel or budget guesthouse, eat at "
            "local places and share a scooter or use local buses."
        )
    return (
        "To make it work: book flights early on a budget airline, stay in a hostel or budget hotel, use the "
        "metro or buses, and eat where the locals eat."
    )


def budget_note(
    destination: str | None,
    origin: str | None,
    days: int | None,
    people: int,
    budget: tuple[int, int] | None,
    style: str,
    nights: int | None = None,
    country: str | None = None,
) -> BudgetNote | None:
    """A note when the stated budget (low, high; the whole trip) is short or tight, else None."""
    if not budget:
        return None
    low, high = budget
    place = (destination or "").strip().title() or "the trip"
    region = region_of(destination, country)
    if region and "luxury" in (style or "").lower() and region in LUXURY_NIGHT_INR and nights:
        night = LUXURY_NIGHT_INR[region]
        need = night * nights
        if low >= need:
            return None
        label = "unrealistic" if high < need else "at_risk"
        lead = (
            f"₹{_inr(high)} is less than a luxury stay usually costs"
            if label == "unrealistic"
            else f"At ₹{_inr(low)} a luxury stay is a stretch"
        )
        return BudgetNote(
            label,
            f"{lead}: a 5-star with a pool in {place} is roughly ₹{_inr(night)} a night or more for two. "
            f"Realistic options: an upper-midscale hotel with a pool and breakfast, fewer nights, or a "
            f"budget nearer ₹{_inr(need)}{'' if nights == 1 else f' for {nights} nights'}. Rough figures: "
            "check today's prices on the booking link.",
        )
    assumed = days is None
    trip = minimum(destination, origin, days or ASSUMED_DAYS, max(1, people), country)
    if trip is None:
        return None
    need = _round_up(trip.total_inr)
    if high >= need * TIGHT_MARGIN:
        return None
    who = f" for {trip.people}" if trip.people > 1 else ""
    span = f"{trip.days} days in {place}{who}" + (" (I assumed 3 days)" if assumed else "")
    parts = (
        f"return travel about ₹{_inr(trip.travel_inr)} and " if trip.travel_inr else ""
    ) + f"about ₹{_inr(trip.daily_inr)} a day for a budget stay, food and local travel"
    each = f" (per person: {parts})"
    if high < need:
        text = (
            f"₹{_inr(high)} won't cover {span}. A realistic minimum is roughly ₹{_inr(need)}{each}. "
            f"{_tips(trip.region)} Or: a trip closer to home, a saving plan to reach it, or a higher budget. "
            "Rough figures: check today's prices on the booking links."
        )
        return BudgetNote("unrealistic", text)
    text = (
        f"₹{_inr(high)} for {span} is tight but doable: the usual minimum is roughly ₹{_inr(need)}{each}. "
        f"{_tips(trip.region)}"
    )
    return BudgetNote("at_risk", text)
