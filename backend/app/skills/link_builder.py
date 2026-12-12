"""
link_builder.py — Builds "Book and do" links from fixed URL templates, and picks official links
from real search results. The model never writes a URL.

Called by: agents/curriculum_agent.py (the Planner, after the steps are built)
Calls:     nothing (pure: standard library only)
Tested in: tests/unit/skills/test_link_builder.py

Two kinds of link, each stored with where it came from (`source`):
  * source "template": a search page on a known site, filled with the facts the user gave
    (Google Flights with IATA codes and dates, Booking.com with check-in/out, IRCTC, Google Maps
    transit for buses). Only built when the facts it needs are known; nothing is guessed.
  * source "search: <query>": a page a web search returned. Visa/entry links are kept only when the
    page is on an official government domain (`is_official`), so a blog never poses as "official".
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from urllib.parse import quote, urlencode, urlsplit

# City -> IATA airport code (main airport). Lower-case keys; aliases included.
IATA: dict[str, str] = {
    "mumbai": "BOM",
    "bombay": "BOM",
    "delhi": "DEL",
    "new delhi": "DEL",
    "bangalore": "BLR",
    "bengaluru": "BLR",
    "pune": "PNQ",
    "chennai": "MAA",
    "hyderabad": "HYD",
    "kolkata": "CCU",
    "ahmedabad": "AMD",
    "goa": "GOI",
    "jaipur": "JAI",
    "kochi": "COK",
    "cochin": "COK",
    "lucknow": "LKO",
    "nagpur": "NAG",
    "indore": "IDR",
    "chandigarh": "IXC",
    "srinagar": "SXR",
    "dehradun": "DED",
    "varanasi": "VNS",
    "amritsar": "ATQ",
    "guwahati": "GAU",
    "leh": "IXL",
    "dubai": "DXB",
    "abu dhabi": "AUH",
    "singapore": "SIN",
    "bangkok": "BKK",
    "phuket": "HKT",
    "bali": "DPS",
    "kuala lumpur": "KUL",
    "london": "LHR",
    "paris": "CDG",
    "rome": "FCO",
    "amsterdam": "AMS",
    "frankfurt": "FRA",
    "zurich": "ZRH",
    "new york": "JFK",
    "tokyo": "NRT",
    "sydney": "SYD",
    "melbourne": "MEL",
    "toronto": "YYZ",
    "maldives": "MLE",
    "male": "MLE",
    "colombo": "CMB",
    "kathmandu": "KTM",
    "doha": "DOH",
    "istanbul": "IST",
    "hong kong": "HKG",
}
# Cities served by Indian Railways (train links only make sense when both ends are here).
INDIAN_CITIES = {
    "mumbai",
    "bombay",
    "delhi",
    "new delhi",
    "bangalore",
    "bengaluru",
    "pune",
    "chennai",
    "hyderabad",
    "kolkata",
    "ahmedabad",
    "goa",
    "jaipur",
    "kochi",
    "cochin",
    "lucknow",
    "nagpur",
    "indore",
    "chandigarh",
    "dehradun",
    "varanasi",
    "amritsar",
    "guwahati",
    "madgaon",
    "agra",
    "haridwar",
    "rishikesh",
    "mysore",
    "udaipur",
    "jodhpur",
    "shimla",
    "manali",
    "nashik",
}
# Government domains: a host ending with one of these, or with a "gov/gouv/gob/go" label before a
# country code, counts as official.
OFFICIAL_SUFFIXES = (
    ".gov",
    ".gov.in",
    ".nic.in",
    "u.ae",
    ".gov.ae",
    ".gov.uk",
    ".europa.eu",
    ".gov.sg",
    ".go.th",
    ".gc.ca",
    ".gov.au",
    ".govt.nz",
    ".admin.ch",
    ".diplo.de",
    ".service-public.fr",
    "france-visas.gouv.fr",
    "vfsglobal.com",
    "blsinternational.com",
    "state.gov",
    "mea.gov.in",
)
# Domains a visa/entry search is limited to (the search providers match subdomains too), so the
# results are government pages. Same list as OFFICIAL_SUFFIXES plus common country gov domains.
OFFICIAL_SEARCH_DOMAINS: tuple[str, ...] = (
    "u.ae",
    "gov.ae",
    "gov.in",
    "nic.in",
    "gov.uk",
    "europa.eu",
    "gov.sg",
    "go.th",
    "gc.ca",
    "gov.au",
    "govt.nz",
    "admin.ch",
    "diplo.de",
    "gouv.fr",
    "state.gov",
    "gov.my",
    "go.id",
    "go.jp",
    "gov.lk",
    "gov.np",
    "gov.tr",
    "gov.qa",
    "gov.sa",
    "gov.om",
    "gov.bh",
    "gov.kw",
    "gov.hk",
    "gov.za",
    "gob.es",
    "esteri.it",
    "government.nl",
    "netherlandsworldwide.nl",
    "vfsglobal.com",
    "blsinternational.com",
    "evisa.gov.tr",
    "immigration.gov.lk",
)
_GOV_LABEL = re.compile(r"(^|\.)(gov|gouv|gob|govt|go|gv)\.[a-z]{2}$")

VISA_PARTNERS = ("vfsglobal.com", "blsinternational.com")  # official application centres, not governments

GOOGLE_FLIGHTS = "https://www.google.com/travel/flights"
BOOKING = "https://www.booking.com/searchresults.html"
IRCTC = "https://www.irctc.co.in/nget/train-search"
MAPS_DIR = "https://www.google.com/maps/dir/"


@dataclass(frozen=True)
class Link:
    kind: str  # flight | train | bus | hotel | visa | tickets | resource
    label: str
    url: str
    source: str  # "template" or "search: <query>"

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class TripFacts:
    destination: str | None = None
    origin: str | None = None
    start: date | None = None
    end: date | None = None
    adults: int | None = None
    nights: int | None = None  # "3 nights", or a "4-day" trip (3 nights)


def iata(city: str | None) -> str | None:
    if not city:
        return None
    key = city.strip().lower()
    if re.fullmatch(r"[a-z]{3}", key) and key.upper() in IATA.values():
        return key.upper()
    return IATA.get(key)


def _date(value: str | None) -> date | None:
    if not value:
        return None
    match = re.search(r"\d{4}-\d{2}-\d{2}", value)
    try:
        return date.fromisoformat(match.group(0)) if match else None
    except ValueError:
        return None


def _adults(party: str | None) -> int | None:
    """'2 adults', '4 friends', 'couple' -> a head count; 'family' alone stays unknown."""
    if not party:
        return None
    text = party.lower()
    number = re.search(r"\d+", text)
    if number:
        return max(1, min(int(number.group(0)), 30))
    if "couple" in text or "honeymoon" in text:
        return 2
    if "solo" in text or text.strip() in {"me", "alone"}:
        return 1
    return None


def _first(facts: Mapping[str, str], *keys: str) -> str | None:
    for key in keys:
        value = facts.get(key)
        if value:
            return str(value)
    return None


def trip_facts(facts: Mapping[str, str]) -> TripFacts:
    """Reads the facts the Clarifier extracted (and the user's answers) for a trip."""
    outbound = _first(facts, "outbound")
    back = _first(facts, "return", "return_date")
    return TripFacts(
        destination=_first(facts, "destination", "city"),
        origin=_first(facts, "origin", "departure_city", "from_city", "from"),
        start=_date(_first(facts, "start_date", "date", "check_in", "checkin", "fixed_date"))
        or _date(outbound),
        end=_date(_first(facts, "end_date", "check_out", "checkout")) or _date(back),
        adults=_adults(_first(facts, "party", "guests", "travellers", "travelers", "group")),
        nights=_nights(facts),
    )


def _nights(facts: Mapping[str, str]) -> int | None:
    for key, less in (("nights", 0), ("duration_nights", 0), ("duration_days", 1)):
        number = re.search(r"\d+", str(facts.get(key) or ""))
        if number:
            nights = int(number.group(0)) - less
            return nights if 1 <= nights <= 60 else None
    return None


def flight_link(trip: TripFacts) -> Link | None:
    to = iata(trip.destination)
    if not to or not trip.start:
        return None
    frm = iata(trip.origin)
    query = f"Flights to {to}" + (f" from {frm}" if frm else "") + f" on {trip.start.isoformat()}"
    if trip.end:
        query += f" through {trip.end.isoformat()}"
    label = f"Flights {frm or ''}{'→' if frm else 'to '}{to}, {trip.start:%d %b}" + (
        f" - {trip.end:%d %b}" if trip.end else ""
    )
    return Link("flight", label, f"{GOOGLE_FLIGHTS}?{urlencode({'q': query}, quote_via=quote)}", "template")


def hotel_link(trip: TripFacts) -> Link | None:
    """Booking.com on the real dates; with only a check-in day, the nights the user gave or 1 night,
    and then the label says it was assumed (the user changes it on the booking page)."""
    if not trip.destination or not trip.start:
        return None
    end, assumed = trip.end, False
    if end is None:
        end, assumed = trip.start + timedelta(days=trip.nights or 1), trip.nights is None
    if end <= trip.start:
        return None
    params = {
        "ss": trip.destination.strip(),
        "checkin": trip.start.isoformat(),
        "checkout": end.isoformat(),
        "group_adults": str(trip.adults or 2),
    }
    label = f"Stays in {trip.destination.strip().title()}, {trip.start:%a %d %b} - {end:%a %d %b}"
    if assumed:
        label += " (1 night assumed: change the dates there)"
    return Link("hotel", label, f"{BOOKING}?{urlencode(params)}", "template")


def _domestic(trip: TripFacts) -> bool:
    return bool(
        trip.origin
        and trip.destination
        and trip.origin.strip().lower() in INDIAN_CITIES
        and trip.destination.strip().lower() in INDIAN_CITIES
    )


def train_link(trip: TripFacts) -> Link | None:
    if not _domestic(trip):
        return None
    assert trip.origin and trip.destination
    label = f"IRCTC train search (official): {trip.origin.title()} → {trip.destination.title()}"
    return Link("train", label, IRCTC, "template")


def bus_link(trip: TripFacts) -> Link | None:
    if not _domestic(trip):
        return None
    assert trip.origin and trip.destination
    params = {"api": "1", "origin": trip.origin, "destination": trip.destination, "travelmode": "transit"}
    label = f"Bus and transit options: {trip.origin.title()} → {trip.destination.title()}"
    return Link("bus", label, f"{MAPS_DIR}?{urlencode(params)}", "template")


TEMPLATES = {"flight": flight_link, "hotel": hotel_link, "train": train_link, "bus": bus_link}


def template_links(kinds: Iterable[str], facts: Mapping[str, str]) -> list[Link]:
    trip = trip_facts(facts)
    links = []
    for kind in kinds:
        build = TEMPLATES.get(kind)
        link = build(trip) if build else None
        if link:
            links.append(link)
    return links


def is_official(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    if not host:
        return False
    domains = {s.lstrip(".") for s in OFFICIAL_SUFFIXES} | set(OFFICIAL_SEARCH_DOMAINS)
    if any(host == d or host.endswith("." + d) for d in domains):
        return True
    return bool(_GOV_LABEL.search(host))


# Never a plan's source: exam-dump / leaked-question sites (cheating), document dumps and Q&A forums.
LOW_QUALITY_DOMAINS: tuple[str, ...] = (
    "scribd.com",
    "quora.com",
    "answers.com",
    "brainly.com",
    "brainly.in",
    "coursehero.com",
    "chegg.com",
    "examtopics.com",
    "pinterest.com",
)
_DUMP_HOST = re.compile(r"dump|braindump|certstud|examcollection|passleader|leaked", re.I)
# a site's fine print, never what the user needs ("Burj Khalifa tickets" -> /privacy-policy: G001)
_BOILERPLATE_PATH = re.compile(
    r"/(?:privacy|terms|cookie|legal|disclaimer|imprint|login|signin|sign-in|careers)(?:[-_/.]|$)", re.I
)


def is_low_quality(url: str) -> bool:
    """A search result that must not become a step's source or a link."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if any(host == d or host.endswith("." + d) for d in LOW_QUALITY_DOMAINS):
        return True
    return bool(_DUMP_HOST.search(host) or _BOILERPLATE_PATH.search(parts.path or ""))


# destination -> the country's internet domain, so a visa link is that country's own government
# (a UAE visa on .ae, not the Indian consulate in Dubai on .gov.in: E036)
COUNTRY_DOMAIN: dict[str, str] = {
    **dict.fromkeys(("dubai", "abu dhabi", "sharjah", "uae", "united arab emirates"), "ae"),
    **dict.fromkeys(("thailand", "bangkok", "phuket", "pattaya", "krabi"), "th"),
    "singapore": "sg",
    **dict.fromkeys(("malaysia", "kuala lumpur", "langkawi"), "my"),
    **dict.fromkeys(("indonesia", "bali", "jakarta"), "id"),
    **dict.fromkeys(("vietnam", "hanoi", "ho chi minh city"), "vn"),
    **dict.fromkeys(("japan", "tokyo", "kyoto", "osaka"), "jp"),
    **dict.fromkeys(("uk", "united kingdom", "london", "england", "scotland"), "uk"),
    **dict.fromkeys(("usa", "united states", "new york", "los angeles", "san francisco"), "gov"),
    **dict.fromkeys(("canada", "toronto", "vancouver"), "ca"),
    **dict.fromkeys(("australia", "sydney", "melbourne"), "au"),
    **dict.fromkeys(("new zealand", "auckland"), "nz"),
    **dict.fromkeys(("sri lanka", "colombo"), "lk"),
    **dict.fromkeys(("france", "paris"), "fr"),
    **dict.fromkeys(("germany", "berlin", "munich"), "de"),
    **dict.fromkeys(("italy", "rome", "venice", "milan"), "it"),
    **dict.fromkeys(("spain", "barcelona", "madrid"), "es"),
    **dict.fromkeys(("switzerland", "zurich", "geneva"), "ch"),
}


def country_domain(destination: str | None) -> str | None:
    text = (destination or "").strip().lower()
    return COUNTRY_DOMAIN.get(text) or next(
        (COUNTRY_DOMAIN[p.strip()] for p in text.split(",") if p.strip() in COUNTRY_DOMAIN), None
    )


SCHENGEN = {"fr", "de", "it", "es", "ch", "nl", "at", "cz", "gr", "pt", "be"}


def visa_search_domains(destination: str | None) -> tuple[str, ...]:
    """The government sites a visa search may look at: the destination country's own (and the EU's
    for a Schengen country) when known, otherwise every official site."""
    domain = country_domain(destination)
    if domain is None:
        return OFFICIAL_SEARCH_DOMAINS
    own = tuple(d for d in OFFICIAL_SEARCH_DOMAINS if d.rsplit(".", 1)[-1] == domain)
    if domain in SCHENGEN:
        own += ("europa.eu",)
    return own or OFFICIAL_SEARCH_DOMAINS


def _visa_ok(url: str, domain: str | None) -> bool:
    """Official, and when the destination's country is known, on that country's domain (or an
    official application partner such as VFS)."""
    if not is_official(url):
        return False
    if domain is None or _partner(url):
        return True
    host = (urlsplit(url).hostname or "").lower()
    return host.rsplit(".", 1)[-1] == domain


INDIA_NAMES = {"india", "bharat", "in"}


def is_domestic(city: str | None, country: str | None = None) -> bool:
    """An Indian destination: no visa search needed for an Indian traveller. `country` is the
    clarifier's label for the destination ("India"), which covers towns not in INDIAN_CITIES."""
    if country and country.strip().lower() in INDIA_NAMES:
        return True
    return bool(city) and city.strip().lower() in INDIAN_CITIES  # type: ignore[union-attr]


def query_kind(query: str) -> str:
    """What a playbook search query looks for: visa | tickets | resource."""
    text = query.lower()
    if "visa" in text or "entry requirement" in text:
        return "visa"
    if "ticket" in text:
        return "tickets"
    return "resource"


def search_links(
    results: Iterable[Mapping[str, str]],
    per_kind: int = 1,
    topic: str = "",
    destination: str | None = None,
    asked: Iterable[str] = (),
) -> list[Link]:
    """Links from search results (each result carries 'query', 'title', 'url').

    Visa links need an official domain; the rest take the first result of their query, the topic's
    official site first (labelled "Official: ..."). A visa query in `asked` that kept no official page
    (dead, unofficial or no result) gets a web search limited to the destination's government sites.
    """
    links: list[Link] = []
    domain = country_domain(destination)
    taken: dict[str, int] = {}
    seen: set[str] = set()
    # a government page beats an official visa-application partner (VFS, BLS); the topic's own site
    # beats a blog; order kept otherwise. Ticket links keep the search order: any government page
    # is not a better ticket ("Raj Bhavan tour booking" for a beach trip: reviewer R01)
    ranked = sorted(results, key=lambda r: _rank(r, topic))
    for result in ranked:
        query, url = result.get("query") or "", result.get("url") or ""
        if not query or not url or url in seen or is_low_quality(url):
            continue
        kind = query_kind(query)
        if taken.get(kind, 0) >= per_kind:
            continue
        if kind == "visa" and not _visa_ok(url, domain):
            continue
        title = (result.get("title") or url).strip()[:110]
        if kind != "visa" and official_for(url, topic) and not title.lower().startswith("official"):
            title = f"Official: {title}"
        links.append(Link(kind, title, url, f"search: {query}"))
        taken[kind] = taken.get(kind, 0) + 1
        seen.add(url)
    visa_query = next((q for q in asked if query_kind(q) == "visa"), None)
    if visa_query and not taken.get("visa"):
        fallback = official_site_search(visa_query, destination)
        if fallback is not None:
            links.append(fallback)
    return links


def _rank(result: Mapping[str, str], topic: str) -> tuple[bool, bool]:
    url = result.get("url") or ""
    if query_kind(result.get("query") or "") == "tickets":
        return (False, False)
    return (_partner(url), not official_for(url, topic))


def official_site_search(query: str, destination: str | None) -> Link | None:
    """A web search limited to the destination country's government sites; None when the country (and
    so its official domain) is unknown."""
    domain = country_domain(destination)
    if domain is None or not destination:
        return None
    sites = " OR ".join(f"site:{d}" for d in visa_search_domains(destination))
    url = "https://www.google.com/search?" + urlencode({"q": f"{query} {sites}"})
    return Link(
        "visa", f"Search {destination.strip().title()}'s official visa sites", url, f"search: {query}"
    )


_TOPIC_STOP = frozenset(
    {
        "the",
        "and",
        "for",
        "exam",
        "exams",
        "official",
        "guide",
        "plan",
        "with",
        "test",
        "prep",
        "crack",
        "clear",
        "pass",
        "associate",
        "certification",
        "certified",
        "my",
        "job",
        "interview",
    }
)


def official_for(url: str, topic: str) -> bool:
    """A government page, or the topic's own site: a host label that IS a word of the topic
    ("aws" -> aws.amazon.com, "ielts" -> ielts.org, "gate" -> gate2027.iitr.ac.in), not a blog that
    merely contains it (gateatzeal.com)."""
    if not url:
        return False
    if is_official(url):
        return True
    words = {w for w in re.findall(r"[a-z]+", topic.lower()) if len(w) >= 3 and w not in _TOPIC_STOP}
    labels = (urlsplit(url).hostname or "").lower().split(".")[:-1]
    return any(re.fullmatch(re.escape(w) + r"\d*", label) for w in words for label in labels)


def _partner(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(host == p or host.endswith("." + p) for p in VISA_PARTNERS)


def fill_query(template: str, values: Mapping[str, str]) -> str | None:
    """'{destination} visa' + {'destination': 'Dubai'} -> 'Dubai visa'; None when a value is missing."""
    names = re.findall(r"{(\w+)}", template)
    if any(not values.get(name) for name in names):
        return None
    return template.format(**{name: str(values[name]).strip() for name in names})
