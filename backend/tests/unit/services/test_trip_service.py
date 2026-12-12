"""
test_trip_service.py — services/trip_service.py with stubbed repositories and a fake PlaceFinder:
pins only for day cards near the trip's place, weather per day, the forecast note, budget in local money.

Tests: app/services/trip_service.py
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.core.errors import NotFoundError
from app.core.user_context import UserContext
from app.services import trip_service

GOAL = uuid.uuid4()
PLACES = {
    "dubai": {"name": "Dubai", "lat": 25.07, "lon": 55.18, "country_code": "ae"},
    "dubai marina, dubai": {"name": "Dubai Marina", "lat": 25.08, "lon": 55.14, "country_code": "ae"},
    "burj khalifa, dubai": {"name": "Burj Khalifa", "lat": 25.19, "lon": 55.27, "country_code": "ae"},
    "old dubai, dubai": {"name": "Old Dubai", "lat": 40.0, "lon": -100.0, "country_code": "us"},  # wrong one
}

SIGHTS = {
    "desert safari": {"name": "Arabian Desert Safari", "lat": 25.18, "lon": 55.45, "country_code": "ae"}
}


class FakeFinder:
    def __init__(self, rate: dict[str, Any] | None = None) -> None:
        self.rate_value = rate if rate is not None else {"rate": 25.0, "date": "2026-12-11"}
        self.forecasts: list[tuple[date, date]] = []
        self.lookups: list[tuple[str, str | None, str | None]] = []

    def geocode(
        self, query: str, store: Any = None, home: str | None = None, within: str | None = None
    ) -> dict[str, Any] | None:
        self.lookups.append((query, home, within))
        return PLACES.get(query.lower())

    def find_sight(
        self, kind: str, place: str, store: Any = None, within: str | None = None
    ) -> dict[str, Any] | None:
        self.lookups.append((f"a {kind} near {place}", None, within))
        return SIGHTS.get(kind)

    def forecast(self, lat: float, lon: float, start: date, end: date, store: Any = None) -> dict[str, Any]:
        self.forecasts.append((start, end))
        return {start.isoformat(): {"max": 26, "min": 19, "rain": 0}}

    def rate(self, base: str, quote: str, store: Any = None) -> dict[str, Any] | None:
        return self.rate_value


def _ctx() -> UserContext:
    return UserContext(db=None, user_id=uuid.uuid4())  # type: ignore[arg-type]


def _stub(
    monkeypatch: pytest.MonkeyPatch,
    goal: Any,
    steps: list[Any],
    starts: dict[Any, datetime],
    entries: dict[str, datetime] | None = None,
) -> None:
    monkeypatch.setattr(trip_service.goal_repository, "get_goal", lambda db, gid: goal)
    monkeypatch.setattr(trip_service.step_repository, "list_steps", lambda db, gid: steps)
    monkeypatch.setattr(trip_service.event_repository, "first_starts_by_title", lambda *_: entries or {})
    monkeypatch.setattr(trip_service.work_session_repository, "first_starts_by_step", lambda db, gid: starts)


def _goal(**extra: Any) -> SimpleNamespace:
    base = {"id": GOAL, "title": "Dubai luxury trip", "plan_shape": "itinerary", "area": "travel"}
    base["deadline"] = datetime(2027, 1, 10, tzinfo=ZoneInfo("Asia/Kolkata"))
    base["budget"] = extra.pop("budget", {"total_inr": 300_000, "per_person": False, "lines": []})
    return SimpleNamespace(**{**base, **extra})


def _step(position: int, title: str) -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), position=position, title=title)


def test_trip_pins_weather_and_money(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _ctx()
    now = ctx.now()
    steps = [
        _step(1, "Apply for UAE visa"),
        _step(2, "Day 1: Arrive · Dubai Marina evening walk"),
        _step(3, "Day 2: Burj Khalifa at sunset + Dubai Mall"),
        _step(4, "Day 3: Old Dubai, souks and abra ride"),
    ]
    starts = {
        steps[1].id: now + timedelta(days=3),
        steps[2].id: now + timedelta(days=4),
        steps[3].id: now + timedelta(days=40),
    }
    _stub(monkeypatch, _goal(), steps, starts)
    finder = FakeFinder()
    out = trip_service.trip_for(ctx, GOAL, finder)  # type: ignore[arg-type]
    assert out is not None and out.found and out.place == "Dubai"
    assert [(p.n, p.place) for p in out.pins] == [(1, "Dubai Marina"), (2, "Burj Khalifa")]  # Texas dropped
    assert [d.position for d in out.days] == [2, 3, 4]  # the visa step is not a day card
    first = (now + timedelta(days=3)).date()
    assert finder.forecasts == [(first, (now + timedelta(days=4)).date())]  # day 3 is 40 days away
    assert out.days[0].weather is not None and out.days[0].weather.max == 26
    assert out.days[2].weather is None and out.forecast_note == trip_service.FAR_NOTE
    assert out.money is not None
    assert (out.money.code, out.money.budget_inr, out.money.budget_local) == ("AED", 300_000, 12_000)
    assert out.money.date == date(2026, 12, 11)


def test_no_money_line_without_a_rate_and_no_local_budget_without_a_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub(monkeypatch, _goal(budget=None), [], {})
    out = trip_service.trip_for(_ctx(), GOAL, FakeFinder())  # type: ignore[arg-type]
    assert out is not None and out.money is not None and out.money.budget_local is None
    _stub(monkeypatch, _goal(), [], {})
    finder = FakeFinder()
    finder.rate_value = None  # type: ignore[assignment]
    out = trip_service.trip_for(_ctx(), GOAL, finder)  # type: ignore[arg-type]
    assert out is not None and out.money is None


def test_unknown_place_leaves_the_map_out(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub(monkeypatch, _goal(title="Trip to Atlantisss"), [_step(1, "Day 1: Arrive")], {})
    out = trip_service.trip_for(_ctx(), GOAL, FakeFinder())  # type: ignore[arg-type]
    assert out is not None and not out.found and out.pins == [] and out.money is None
    assert out.forecast_note is None


@pytest.mark.parametrize(
    ("title", "place"),
    [
        ("Book a Luxury Hotel in Bangalore", "Bangalore"),
        ("Book a Luxury Hotel in Bengaluru for 1 night", "Bengaluru"),
        ("Goa hotel booking", "Goa"),
        ("Find a hotel in Pune", "Pune"),
    ],
)
def test_an_indian_city_is_looked_up_at_home_and_has_no_foreign_money(
    monkeypatch: pytest.MonkeyPatch, title: str, place: str
) -> None:
    """Production, 12 Dec 2026: a Bangalore hotel plan showed a map of Leipzig and its budget in euros."""
    monkeypatch.setitem(PLACES, place.lower(), {"name": place, "lat": 13, "lon": 77, "country_code": "in"})
    _stub(monkeypatch, _goal(title=title), [_step(1, "Day 1: Cubbon Park walk")], {})
    finder = FakeFinder()
    out = trip_service.trip_for(_ctx(), GOAL, finder)  # type: ignore[arg-type]
    assert out is not None and out.found and out.place == place and out.money is None
    assert finder.lookups[0] == (place, "in", None)
    assert finder.lookups[1] == (f"Cubbon Park, {place}", None, "in")


def test_other_plans_have_no_trip_and_unknown_goals_404(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub(monkeypatch, _goal(plan_shape="effort", area="learning"), [], {})
    assert trip_service.trip_for(_ctx(), GOAL, FakeFinder()) is None  # type: ignore[arg-type]
    _stub(monkeypatch, None, [], {})
    with pytest.raises(NotFoundError):
        trip_service.trip_for(_ctx(), GOAL, FakeFinder())  # type: ignore[arg-type]


def test_a_countdown_trip_dates_its_days_from_departure_not_from_the_prep_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """User test T1 (12 Dec 2026): a countdown plan's "Day N" steps are prep sessions before the trip;
    the weather must be for the trip days (departure + N - 1), and generic titles get no pin."""
    ctx = _ctx()
    departure = ctx.now() + timedelta(days=5)
    steps = [
        _step(1, "Check the UAE tourist eVisa requirements"),
        _step(4, "Day 1: Arrive in Dubai and keep it light"),
        _step(5, "Day 2: Views and waterfront Dubai"),
        _step(6, "Day 3: Burj Khalifa at sunset"),
    ]
    prep = {s.id: ctx.now() + timedelta(days=1) for s in steps}  # all prep sessions are tomorrow
    _stub(monkeypatch, _goal(plan_shape="countdown", deadline=departure), steps, prep)
    finder = FakeFinder()
    out = trip_service.trip_for(ctx, GOAL, finder)  # type: ignore[arg-type]
    assert out is not None
    first = departure.date()
    assert [d.date for d in out.days] == [first, first + timedelta(days=1), first + timedelta(days=2)]
    assert finder.forecasts == [(first, first + timedelta(days=2))]
    assert [(p.n, p.place) for p in out.pins] == [(3, "Burj Khalifa")]  # no pin for "Views" or plain "Dubai"


def test_an_approved_trip_takes_its_days_from_the_calendar_and_every_day_gets_a_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The goal is due at the END of the trip, so Day 1 is not the due date. A day that names only a kind
    of sight ("desert safari") still gets its pin, labelled with the place the map found."""
    ctx = _ctx()
    first = datetime(2027, 1, 8, tzinfo=ctx.tz)
    steps = [
        _step(1, "Day 1: Dubai Marina walk"),
        _step(2, "Day 2: Burj Khalifa"),
        _step(3, "Day 3: Private desert safari and dinner"),
    ]
    due = first + timedelta(days=2, hours=23, minutes=59)
    entries = {steps[0].title: first, steps[2].title: first + timedelta(days=2)}  # Day 2's was deleted
    for calendar in (entries, {}):  # with no entries left, the days count back from the due date
        _stub(monkeypatch, _goal(plan_shape="countdown", deadline=due), steps, {}, calendar)
        out = trip_service.trip_for(ctx, GOAL, FakeFinder())  # type: ignore[arg-type]
        assert out is not None
        assert [d.date for d in out.days] == [first.date() + timedelta(days=n) for n in range(3)]
        assert [(p.n, p.place) for p in out.pins] == [
            (1, "Dubai Marina"),
            (2, "Burj Khalifa"),
            (3, "Arabian Desert Safari"),
        ]


def test_the_forecast_window_counts_from_the_utc_date(monkeypatch: pytest.MonkeyPatch) -> None:
    """User test T1: at 01:15 in India it is still yesterday in UTC, and Open-Meteo refuses dates past
    UTC today + 15. Day 1 is local today + 15 (allowed in UTC terms only up to the day before)."""
    india = ZoneInfo("Asia/Kolkata")
    fixed = datetime(2026, 12, 12, 1, 15, tzinfo=india)  # = 11 Dec 19:45 UTC
    ctx = _ctx()
    monkeypatch.setattr(UserContext, "now", lambda self: fixed)
    departure = datetime(2026, 12, 26, 0, 0, tzinfo=india)
    steps = [_step(1, "Day 1: Arrive"), _step(2, "Day 2: Burj Khalifa"), _step(3, "Day 3: Old Dubai")]
    _stub(monkeypatch, _goal(plan_shape="countdown", deadline=departure), steps, {})
    finder = FakeFinder()
    trip_service.trip_for(ctx, GOAL, finder)  # type: ignore[arg-type]
    assert finder.forecasts == [(date(2026, 12, 26), date(2026, 12, 26))]  # 27 Dec is past UTC 11 Dec + 15
