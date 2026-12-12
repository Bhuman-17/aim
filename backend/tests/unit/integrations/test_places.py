"""
test_places.py — Nominatim / Open-Meteo / Frankfurter client: parsing, 1 request a second, caching
(process and shared store), errors not cached, off switch. HTTP is mocked; nothing leaves the machine.

Tests: app/integrations/places.py
"""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pytest

from app.integrations.places import PlaceFinder, lookup_key


class Clock:
    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


class Store:
    def __init__(self) -> None:
        self.rows: dict[str, Any] = {}

    def get(self, key: str, max_age: int) -> tuple[bool, Any]:
        return (key in self.rows, self.rows.get(key))

    def put(self, key: str, kind: str, value: Any) -> None:
        self.rows[key] = value


def finder(
    handler, clock: Clock | None = None, enabled: bool = True
) -> tuple[PlaceFinder, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    clock = clock or Clock()
    client = httpx.Client(transport=httpx.MockTransport(record))
    return PlaceFinder(
        enabled=enabled, user_agent="AIm test", client=client, clock=clock, sleep=clock.sleep
    ), calls


DUBAI = [{"lat": "25.07", "lon": "55.18", "name": "Dubai", "address": {"country_code": "ae"}}]


def test_geocode_parses_and_sends_a_user_agent() -> None:
    places, calls = finder(lambda r: httpx.Response(200, json=DUBAI))
    assert places.geocode("Dubai") == {"name": "Dubai", "lat": 25.07, "lon": 55.18, "country_code": "ae"}
    assert calls[0].headers["User-Agent"] == "AIm test"
    assert calls[0].url.params["accept-language"] == "en"


def _row(name: str, country: str, importance: float) -> dict:
    return {
        "lat": "1",
        "lon": "2",
        "name": name,
        "importance": importance,
        "address": {"country_code": country},
    }


def test_a_namesake_at_home_wins_unless_the_one_abroad_is_famous() -> None:
    """The real Nominatim order and importances for "Salem" and "Paris" (12 Dec 2026)."""
    salem = [_row("Salem", "us", 0.59), _row("Salem", "in", 0.52)]
    places, calls = finder(lambda r: httpx.Response(200, json=salem))
    assert places.geocode("Salem", home="in")["country_code"] == "in"
    assert places.geocode("Salem")["country_code"] == "us"  # its own cache entry
    assert len(calls) == 2
    paris = [_row("Paris", "fr", 0.9), _row("Paris", "in", 0.2)]
    places, _ = finder(lambda r: httpx.Response(200, json=paris))
    assert places.geocode("Paris", home="in")["country_code"] == "fr"


@pytest.mark.parametrize("city", ["Bangalore", "Bengaluru", "Goa", "Pune"])
def test_indian_cities_are_found_in_india(city: str) -> None:
    rows = [_row(city, "de", 0.6), _row(city, "in", 0.64)]
    places, calls = finder(lambda r: httpx.Response(200, json=rows))
    assert places.geocode(city, home="in")["country_code"] == "in"
    assert calls[0].url.params["limit"] == "8"


def test_a_sight_is_searched_only_in_the_trips_country() -> None:
    places, calls = finder(lambda r: httpx.Response(200, json=DUBAI))
    places.geocode("Dubai Mall, Dubai", within="ae")
    assert calls[0].url.params["countrycodes"] == "ae"


def test_a_kind_of_sight_is_a_place_to_visit_never_a_shop_or_a_namesake() -> None:
    """Nominatim's real order for "desert safari, Dubai" starts with a travel agency."""
    rows = [
        _row("Abex Tours Desert Safari", "ae", 0.0) | {"category": "shop"},
        _row("Arabian Desert Safari", "ae", 0.0) | {"category": "tourism"},
    ]
    places, _ = finder(lambda r: httpx.Response(200, json=rows))
    assert places.find_sight("desert safari", "Dubai", within="ae")["name"] == "Arabian Desert Safari"
    museum = [_row("Goa Chitra Museum", "in", 0.1) | {"category": "tourism"}]
    places, _ = finder(lambda r: httpx.Response(200, json=museum))
    assert places.find_sight("beach", "Goa", within="in") is None


def test_geocode_waits_one_second_between_requests() -> None:
    clock = Clock()
    places, calls = finder(lambda r: httpx.Response(200, json=DUBAI), clock)
    places.geocode("Dubai")
    places.geocode("Dubai Marina")
    assert len(calls) == 2
    assert clock.slept == [1.0]


def test_answers_are_cached_in_process_and_in_the_store() -> None:
    store = Store()
    places, calls = finder(lambda r: httpx.Response(200, json=DUBAI))
    places.geocode("Dubai", store)
    places.geocode(" dubai ", store)  # same words: the process cache answers
    assert len(calls) == 1
    assert store.rows[lookup_key("place", "Dubai")]["name"] == "Dubai"
    fresh, fresh_calls = finder(lambda r: httpx.Response(500))
    assert fresh.geocode("Dubai", store)["lat"] == 25.07  # another process: the shared store answers
    assert fresh_calls == []


def test_not_found_is_cached_but_errors_are_not() -> None:
    places, calls = finder(lambda r: httpx.Response(200, json=[]))
    assert places.geocode("Atlantisss") is None
    assert places.geocode("Atlantisss") is None
    assert len(calls) == 1
    broken, broken_calls = finder(lambda r: httpx.Response(503))
    assert broken.geocode("Dubai") is None
    assert broken.geocode("Dubai") is None
    assert len(broken_calls) == 2


def test_forecast_parses_daily_values() -> None:
    body = {
        "daily": {
            "time": ["2026-12-25", "2026-12-26"],
            "temperature_2m_max": [26.4, 27.0],
            "temperature_2m_min": [18.6, None],
            "precipitation_probability_max": [0, 10],
        }
    }
    places, calls = finder(lambda r: httpx.Response(200, json=body))
    out = places.forecast(25.07, 55.18, date(2026, 12, 25), date(2026, 12, 26))
    assert out == {"2026-12-25": {"max": 26, "min": 19, "rain": 0}}  # a day without a low is left out
    assert calls[0].url.params["start_date"] == "2026-12-25"


def test_rate_reads_the_rate_and_its_date_and_404_means_no_rate() -> None:
    places, _ = finder(
        lambda r: httpx.Response(
            200, json={"date": "2026-12-11", "base": "AED", "quote": "INR", "rate": 25.196}
        )
    )
    assert places.rate("AED", "INR") == {"rate": 25.196, "date": "2026-12-11"}
    missing, calls = finder(lambda r: httpx.Response(404, json={"message": "not found"}))
    assert missing.rate("XYZ", "INR") is None
    assert missing.rate("XYZ", "INR") is None
    assert len(calls) == 1  # "no such currency" is an answer: cached


def test_off_switch_makes_no_calls() -> None:
    places, calls = finder(lambda r: httpx.Response(200, json=DUBAI), enabled=False)
    assert places.geocode("Dubai") is None
    assert places.rate("AED", "INR") is None
    assert calls == []
