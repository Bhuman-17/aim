"""
places.py — The free outside services behind a trip's extras: OpenStreetMap Nominatim (place ->
coordinates and country), Open-Meteo (daily forecast) and Frankfurter (exchange rate with its date).

Called by: services/trip_service.py
Calls:     nominatim.openstreetmap.org, api.open-meteo.com, api.frankfurter.dev over HTTPS (httpx)
Tested in: tests/unit/integrations/test_places.py (HTTP is mocked; no real calls)

Rules:
  * Nominatim's usage policy: at most ONE request a second from this process (a lock + clock), a
    User-Agent naming the app (+ SUPPORT_EMAIL as contact when set), results cached. No bulk use.
  * Everything is cached twice: in this process (LRU) and, when the caller passes a LookupStore, in the
    shared `lookup_cache` table (migration 0022; keys are hashes, so no place text is stored).
    Places are kept 90 days, rates 12 hours, forecasts 3 hours.
  * "Not found" is cached like an answer; errors and timeouts are not (a later visit tries again).
  * Every failure returns None: the trip page then simply leaves that part out.
  * TRIP_EXTRAS_ENABLED=false turns all three off (tests force it off in tests/conftest.py).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections import OrderedDict
from collections.abc import Callable
from datetime import date
from threading import Lock
from typing import Any, Protocol

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
FRANKFURTER = "https://api.frankfurter.dev/v2/rate"
TIMEOUT_SECONDS = 4.0
NOMINATIM_GAP_SECONDS = 1.0
CACHE_SIZE = 512
PLACE_CANDIDATES = 8
HOME_MARGIN = 0.15  # how much less known (Nominatim importance, 0..1) a place at home may be and still win
PLACE_TTL = 90 * 24 * 3600
RATE_TTL = 12 * 3600
WEATHER_TTL = 3 * 3600


class LookupStore(Protocol):
    """A shared cache. get -> (found, value-or-None) for rows younger than max_age seconds."""

    def get(self, key: str, max_age: int) -> tuple[bool, Any]: ...

    def put(self, key: str, kind: str, value: Any) -> None: ...


def lookup_key(kind: str, *parts: object) -> str:
    """A hash of the kind and its normalised inputs, so place names are never stored in clear."""
    text = json.dumps([kind, *[" ".join(str(p).lower().split()) for p in parts]])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _country(row: dict[str, Any]) -> str:
    return str((row.get("address") or {}).get("country_code") or "").lower()


def _importance(row: dict[str, Any]) -> float:
    try:
        return float(row.get("importance") or 0)
    except (TypeError, ValueError):
        return 0.0


def _best_row(rows: list[dict[str, Any]], home: str | None) -> dict[str, Any]:
    """Nominatim's first answer, unless the user's own country has one nearly as well known."""
    top = rows[0]
    if not home or _country(top) == home:
        return top
    for row in rows[1:]:
        if _country(row) == home and _importance(row) >= _importance(top) - HOME_MARGIN:
            return row
    return top


SIGHT_CATEGORIES = {"tourism", "leisure", "natural", "historic", "amenity", "boundary", "place"}


def _is_sight(row: dict[str, Any], kind: str) -> bool:
    """A place to visit whose name holds every word of the kind (not a travel agency or a street)."""
    name = set(re.findall(r"\w+", str(row.get("name") or "").lower()))
    return row.get("category") in SIGHT_CATEGORIES and set(kind.lower().split()) <= name


class PlaceFinder:
    def __init__(
        self,
        enabled: bool = True,
        user_agent: str = "AIm trip planner/1.0",
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._enabled = enabled
        self._agent = user_agent
        self._client = client
        self._clock = clock
        self._sleep = sleep
        self._cache: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = Lock()
        self._nominatim_lock = Lock()
        self._last_nominatim = -NOMINATIM_GAP_SECONDS

    # ----- public -----

    def geocode(
        self,
        query: str,
        store: LookupStore | None = None,
        home: str | None = None,
        within: str | None = None,
    ) -> dict[str, Any] | None:
        """{name, lat, lon, country_code} for a free-text place, or None (not found / off / error).
        `home`: the user's country code; a place there wins over a similarly known namesake abroad
        (Salem, India before Salem, USA), while a famous one abroad (Paris) stays.
        `within`: only this country (a day's sight belongs to the trip's country)."""
        query = " ".join(query.split())
        if not query:
            return None
        return self._cached(
            lookup_key("place", query, *([f"home:{home}", f"within:{within}"] if home or within else [])),
            "place",
            PLACE_TTL,
            store,
            lambda: self._geocode(query, home, within),
        )

    def find_sight(
        self, kind: str, place: str, store: LookupStore | None = None, within: str | None = None
    ) -> dict[str, Any] | None:
        """A sight of this kind near the place ("desert safari", "Dubai") whose own name says so, or None.
        Shops, streets and offices that merely share the words are skipped."""
        return self._cached(
            lookup_key("place", kind, place, "sight", f"within:{within}"),
            "place",
            PLACE_TTL,
            store,
            lambda: self._geocode(f"{kind}, {place}", None, within, sight=kind),
        )

    def forecast(
        self, lat: float, lon: float, start: date, end: date, store: LookupStore | None = None
    ) -> dict[str, Any] | None:
        """{"YYYY-MM-DD": {max, min, rain}} from Open-Meteo for start..end, or None."""
        key = lookup_key("weather", round(lat, 2), round(lon, 2), start, end)
        return self._cached(key, "weather", WEATHER_TTL, store, lambda: self._forecast(lat, lon, start, end))

    def rate(self, base: str, quote: str, store: LookupStore | None = None) -> dict[str, Any] | None:
        """{rate, date}: how many `quote` for one `base` (Frankfurter), or None."""
        return self._cached(
            lookup_key("rate", base, quote), "rate", RATE_TTL, store, lambda: self._rate(base, quote)
        )

    # ----- cache -----

    def _cached(
        self, key: str, kind: str, ttl: int, store: LookupStore | None, fetch: Callable[[], tuple[Any, bool]]
    ) -> Any:
        if not self._enabled:
            return None
        now = self._clock()
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None and now - hit[0] < ttl:
                self._cache.move_to_end(key)
                return hit[1]
        if store is not None:
            found, saved = store.get(key, ttl)
            if found:
                self._remember(key, saved)
                return saved
        value, definite = fetch()
        if definite:  # an answer, including "not found"; errors are retried on the next visit
            self._remember(key, value)
            if store is not None:
                store.put(key, kind, value)
        return value

    def _remember(self, key: str, value: Any) -> None:
        with self._lock:
            self._cache[key] = (self._clock(), value)
            self._cache.move_to_end(key)
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)

    # ----- HTTP -----

    def _get(self, url: str, params: dict[str, Any], headers: dict[str, str] | None = None) -> Any:
        headers = {"User-Agent": self._agent, **(headers or {})}
        if self._client is not None:
            response = self._client.get(url, params=params, headers=headers)
        else:
            with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
                response = client.get(url, params=params, headers=headers)
        response.raise_for_status()
        return response.json()

    def _geocode(
        self, query: str, home: str | None = None, within: str | None = None, sight: str | None = None
    ) -> tuple[dict[str, Any] | None, bool]:
        params: dict[str, Any] = {
            "q": query,
            "format": "jsonv2",
            "limit": PLACE_CANDIDATES if home or sight else 1,
            "addressdetails": 1,
            "accept-language": "en",
        }
        if within:
            params["countrycodes"] = within
        with self._nominatim_lock:  # one request a second (Nominatim usage policy)
            wait = self._last_nominatim + NOMINATIM_GAP_SECONDS - self._clock()
            if wait > 0:
                self._sleep(wait)
            try:
                rows = self._get(NOMINATIM, params)
            except (httpx.HTTPError, ValueError) as error:
                logger.warning("Nominatim search failed (%s)", type(error).__name__)
                return None, False
            finally:
                self._last_nominatim = self._clock()
        if sight:
            rows = [r for r in rows or [] if _is_sight(r, sight)]
        if not rows:
            return None, True
        row = _best_row(rows, home)
        try:
            lat, lon = float(row["lat"]), float(row["lon"])
        except (KeyError, TypeError, ValueError):
            return None, True
        name = str(row.get("name") or row.get("display_name") or query).split(",")[0][:80]
        country = _country(row) or None
        return {"name": name, "lat": lat, "lon": lon, "country_code": country}, True

    def _forecast(self, lat: float, lon: float, start: date, end: date) -> tuple[dict[str, Any] | None, bool]:
        params = {
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "auto",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        try:
            daily = self._get(OPEN_METEO, params).get("daily") or {}
            days = daily["time"]
            highs, lows = daily["temperature_2m_max"], daily["temperature_2m_min"]
            rain = daily.get("precipitation_probability_max") or [None] * len(days)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
            logger.warning("Open-Meteo forecast failed (%s)", type(error).__name__)
            return None, False
        out: dict[str, Any] = {}
        for day, high, low, chance in zip(days, highs, lows, rain, strict=False):
            if high is None or low is None:
                continue
            out[str(day)] = {
                "max": round(float(high)),
                "min": round(float(low)),
                "rain": None if chance is None else round(float(chance)),
            }
        return out, True

    def _rate(self, base: str, quote: str) -> tuple[dict[str, Any] | None, bool]:
        try:
            body = self._get(f"{FRANKFURTER}/{base.upper()}/{quote.upper()}", {})
            value, day = float(body["rate"]), str(body["date"])
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:  # a currency Frankfurter doesn't carry
                return None, True
            logger.warning("Frankfurter rate failed (HTTP %s)", error.response.status_code)
            return None, False
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            logger.warning("Frankfurter rate failed (%s)", type(error).__name__)
            return None, False
        if value <= 0:
            return None, True
        return {"rate": value, "date": day}, True


_finder: PlaceFinder | None = None


def get_place_finder() -> PlaceFinder:
    """The process-wide finder (shared cache and Nominatim clock)."""
    global _finder
    if _finder is None:
        settings = get_settings()
        agent = "AIm trip planner/1.0"
        if settings.support_email:
            agent += f" (contact: {settings.support_email})"
        _finder = PlaceFinder(enabled=settings.trip_extras_enabled, user_agent=agent)
    return _finder
