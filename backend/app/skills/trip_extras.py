"""
trip_extras.py — The pure rules behind a trip's map, weather and money line: which place a trip is
about, which place each day card is about, which days the weather forecast can cover, the local
currency of a country, and rupees to local money.

Called by: services/trip_service.py
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_trip_extras.py

Numbers never come from the model: coordinates come from OpenStreetMap (Nominatim), temperatures from
Open-Meteo, exchange rates from Frankfurter; this file only decides what to ask and does the arithmetic.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

MAX_PINS = 6  # one geocode a second (Nominatim's rule): a week's trip costs at most 7 requests, once
FORECAST_DAYS = 16  # Open-Meteo forecasts today + 15 days, counted from the UTC date (pass that as today)

_DAY = re.compile(r"^\s*day\s*\d+\s*(?:[:\-–—.,)]\s*|\s+)", re.I)
_SPLIT = re.compile(r"\s*(?:\+|&|,|;|/|\band\b|\bthen\b|\bwith\b|\bplus\b|\(|·|–|—|-\s)\s*", re.I)
_DAY_FILLER = re.compile(
    r"\b(?:arrive|arrival|arriving|depart|departure|fly|flight|home|check[- ]?in|check[- ]?out|"
    r"at sunset|at sunrise|at night|in the evening|evening|morning|afternoon|night|sunset|sunrise|"
    r"walk|tour|visit|explore|exploring|relax|relaxing|free time|rest|day trip to|trip to|"
    r"leisure|shopping at|dinner at|lunch at|breakfast at|private|guided|half[- ]day|full[- ]day)\b",
    re.I,
)
_TRIP_PATTERNS = (
    re.compile(r"\b(?:trip|travel|journey|holiday|vacation|honeymoon|getaway|tour|visit)\s+to\s+(.+)", re.I),
    re.compile(r"\b(?:days?|nights?|weekend|week)\s+in\s+(.+)", re.I),
    re.compile(r"\bvisit(?:ing)?\s+(.+)", re.I),
    re.compile(r"^(.+?)\s+(?:trip|travel|holiday|vacation|honeymoon|getaway|tour|itinerary)\b", re.I),
    # "Book a Luxury Hotel in Bangalore", "Stay near Candolim": the place comes AFTER the little word
    # (production, 12 Dec 2026: the part before it, "Book Hotel", was looked up and found in Leipzig)
    re.compile(r"\b(?:in|at|near|around)\s+(.+)", re.I),
    re.compile(r"\bto\s+(.+)", re.I),
    re.compile(r"\b(?:[Hh]otel|[Ss]tay|[Rr]esort)\b.*\bfor\s+([A-Z].+)"),  # "Luxury hotel plan for Pune"
)
_TITLE_FILLER = re.compile(
    r"\b(?:plan|my|a|an|the|our|family|solo|luxury|budget|cheap|relaxed|romantic|weekend|week|"
    r"relaxing|fun|easy|quiet|cosy|cozy|outdoors?|days?|nights?|\d+|for|with|kids|friends|parents|wife|husband|in|on|from|of|december|january|"
    r"february|march|april|may|june|july|august|september|october|november|dec|jan|feb|mar|apr|jun|"
    r"jul|aug|sep|sept|oct|nov|book|booking|reserve|find|choose|get|hotels?|resorts?|villas?|hostels?|"
    r"homestays?|airbnb|rooms?|stay|staycation|accommodation|flights?|tickets?|trains?)\b",
    re.I,
)

# The country a user plans from, by their clock: an ambiguous city ("Salem") is looked for there first.
HOME_COUNTRY = {"Asia/Kolkata": "in", "Asia/Calcutta": "in"}


def home_country(timezone: str | None) -> str | None:
    """The user's country as a Nominatim code from their time zone ("Asia/Kolkata" -> "in"), or None."""
    return HOME_COUNTRY.get(timezone or "")


# ISO 3166-1 alpha-2 (Nominatim's country_code) -> ISO 4217. Places Indians travel to most, plus neighbours.
COUNTRY_CURRENCY: dict[str, str] = {
    "in": "INR",
    "ae": "AED",
    "th": "THB",
    "sg": "SGD",
    "my": "MYR",
    "id": "IDR",
    "lk": "LKR",
    "np": "NPR",
    "bt": "BTN",
    "mv": "MVR",
    "bd": "BDT",
    "vn": "VND",
    "kh": "KHR",
    "ph": "PHP",
    "jp": "JPY",
    "kr": "KRW",
    "cn": "CNY",
    "hk": "HKD",
    "tw": "TWD",
    "mo": "MOP",
    "us": "USD",
    "ca": "CAD",
    "mx": "MXN",
    "br": "BRL",
    "ar": "ARS",
    "gb": "GBP",
    "ie": "EUR",
    "fr": "EUR",
    "de": "EUR",
    "it": "EUR",
    "es": "EUR",
    "pt": "EUR",
    "nl": "EUR",
    "be": "EUR",
    "at": "EUR",
    "gr": "EUR",
    "fi": "EUR",
    "hr": "EUR",
    "si": "EUR",
    "sk": "EUR",
    "ee": "EUR",
    "lv": "EUR",
    "lt": "EUR",
    "lu": "EUR",
    "mt": "EUR",
    "cy": "EUR",
    "ch": "CHF",
    "no": "NOK",
    "se": "SEK",
    "dk": "DKK",
    "is": "ISK",
    "cz": "CZK",
    "pl": "PLN",
    "hu": "HUF",
    "ro": "RON",
    "bg": "BGN",
    "tr": "TRY",
    "ge": "GEL",
    "az": "AZN",
    "am": "AMD",
    "kz": "KZT",
    "uz": "UZS",
    "ru": "RUB",
    "sa": "SAR",
    "qa": "QAR",
    "om": "OMR",
    "kw": "KWD",
    "bh": "BHD",
    "jo": "JOD",
    "il": "ILS",
    "eg": "EGP",
    "ma": "MAD",
    "za": "ZAR",
    "ke": "KES",
    "tz": "TZS",
    "mu": "MUR",
    "sc": "SCR",
    "au": "AUD",
    "nz": "NZD",
    "fj": "FJD",
}


def linked_destination(links: Iterable[Mapping[str, object]] | None) -> str | None:
    """The city the plan was made for, from its own Booking.com city link (built from the user's
    destination, skills/link_builder.hotel_link); None when the plan has no such link."""
    for link in links or []:
        if link.get("kind") == "hotel" and link.get("source") == "template":
            city = parse_qs(urlsplit(str(link.get("url") or "")).query).get("ss", [""])[0].strip()
            if city:
                return city[:80]
    return None


def destination(title: str) -> str | None:
    """The place a trip is about, from its title ("Dubai luxury trip" -> "Dubai"), or None."""
    text = " ".join(title.split())
    for pattern in _TRIP_PATTERNS:
        for match in pattern.finditer(text):
            place = _clean_place(match.group(1))
            if place:
                return place
    return _clean_place(text)


def _clean_place(text: str) -> str | None:
    text = re.split(r"\s+(?:for|with|in|on|from|by|before|after|this|next)\s+", text, maxsplit=1, flags=re.I)[
        0
    ]
    text = re.sub(
        r"\b(?:trip|travel|holiday|vacation|honeymoon|getaway|tour|itinerary)\b", " ", text, flags=re.I
    )
    words = _TITLE_FILLER.sub(" ", re.sub(r"[^\w\s'.-]", " ", text))
    place = " ".join(words.split()).strip(" .-'")
    return place[:80] or None


# Words a model uses for what a day is ABOUT, not where: "Day 2: Views and waterfront Dubai" names no place.
_GENERIC = {
    "views",
    "view",
    "waterfront",
    "sights",
    "sightseeing",
    "shopping",
    "desert",
    "beach",
    "beaches",
    "day",
    "last",
    "first",
    "final",
    "light",
    "keep",
    "it",
    "premium",
    "outlook",
    "city",
    "highlights",
    "food",
    "culture",
    "markets",
    "market",
    "nightlife",
    "adventure",
    "experience",
    "experiences",
    "local",
    "best",
    "easy",
    "slow",
    "safari",
    "dinner",
    "lunch",
    "breakfast",
    "spa",
    "pool",
    "hotel",
    "resort",
    "return",
}
_LEADING = re.compile(r"^(?:in|at|to|around|near|from|of|the)\s+", re.I)


def day_place(title: str, destination: str | None = None) -> str | None:
    """The first named place of a day card ("Day 2: Burj Khalifa at sunset + Dubai Mall" -> "Burj Khalifa").

    None when the step isn't a day card ("Book flights"), names no place ("Day 6: Rest",
    "Day 2: Views and waterfront Dubai") or only the trip's own city ("Day 1: Arrive in Dubai").
    A place must keep a capitalised word that isn't one of the generic day words.
    """
    match = _DAY.match(title)
    if not match:
        return None
    for part in _SPLIT.split(title[match.end() :]):  # "Arrive · Dubai Marina": skip the empty "Arrive"
        words = _DAY_FILLER.sub(" ", re.sub(r"[^\w\s'.-]", " ", part or ""))
        place = _LEADING.sub("", " ".join(words.split()[:6])).strip(" .-'")
        named = [w for w in place.split() if w[:1].isupper() and w.lower() not in _GENERIC]
        if len(place) < 3 or not named:
            continue
        if destination and place.lower() == destination.lower():
            continue
        if all(
            w.lower() in _GENERIC or (destination and w.lower() == destination.lower()) for w in place.split()
        ):
            continue
        return place
    return None


_SIGHT_KIND = re.compile(
    r"\b(desert safari|jungle safari|safari|desert|beach|waterfall|fort|palace|museum|aquarium|zoo|"
    r"botanical garden|spice plantation|plantation|tea garden|vineyard|lighthouse|backwaters|souk)(?:e?s)?\b",
    re.I,
)


def day_sight(title: str) -> str | None:
    """The KIND of sight of a day card that names no place ("Day 3: Private desert safari" -> "desert
    safari"), so the map can look for one near the destination; None when the day has none ("Day 6: Rest")."""
    match = _DAY.match(title)
    found = _SIGHT_KIND.search(title[match.end() :]) if match else None
    return found.group(1).lower() if found else None


def days_from_known(numbers: Mapping[str, int], known: Mapping[str, date]) -> dict[str, date]:
    """{id: date} for every "Day N" id: a known date stays, the others count on from the earliest known
    day, so a trip's days are always consecutive. Empty when no date is known."""
    anchors = sorted((numbers[i], d) for i, d in known.items() if i in numbers)
    if not anchors:
        return {}
    number, day = anchors[0]
    return {i: known.get(i) or day + timedelta(days=n - number) for i, n in numbers.items()}


def day_number(title: str) -> int | None:
    """The N of "Day N: ..." (the map pin's number), or None."""
    match = re.match(r"^\s*day\s*(\d+)", title, re.I)
    return int(match.group(1)) if match else None


MAX_TRIP_DAYS = 30


def trip_day_dates(steps: list[tuple[int, str]], start: date, end: date | None = None) -> dict[int, date]:
    """{step position: its date} for the "Day N" steps of a trip starting on `start`: Day 1 is the first
    day. Steps without a day number (visa, bookings) are prep work and are not in it; a day past `end`
    (or past MAX_TRIP_DAYS) and a repeated day number are left out."""
    last = end or date.fromordinal(start.toordinal() + MAX_TRIP_DAYS - 1)
    out: dict[int, date] = {}
    seen: set[int] = set()
    for position, title in steps:
        number = day_number(title)
        if number is None or number < 1 or number in seen:
            continue
        day = date.fromordinal(start.toordinal() + number - 1)
        if day <= last:
            seen.add(number)
            out[position] = day
    return out


def forecast_window(days: list[date], today: date) -> tuple[date, date] | None:
    """(first, last) of the trip days Open-Meteo can forecast now, or None (all past or too far ahead)."""
    last_forecast = date.fromordinal(today.toordinal() + FORECAST_DAYS - 1)
    usable = sorted(d for d in days if today <= d <= last_forecast)
    return (usable[0], usable[-1]) if usable else None


def currency_for(country_code: str | None) -> str | None:
    """ISO 4217 code for a Nominatim country code, or None when unknown."""
    return COUNTRY_CURRENCY.get((country_code or "").lower())


def to_local(amount_inr: int, inr_per_unit: float) -> int:
    """Rupees in local money at `inr_per_unit` rupees for one unit, rounded to whole units."""
    if inr_per_unit <= 0:
        raise ValueError("rate must be positive")
    return round(amount_inr / inr_per_unit)
