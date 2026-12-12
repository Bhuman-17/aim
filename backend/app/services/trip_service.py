"""
trip_service.py — A travel plan's extras for its page: numbered map pins for the day cards (OpenStreetMap),
the forecast per day (Open-Meteo) and the budget in local money with the rate's date (Frankfurter).

Called by: api/routes/goal_routes.py (GET /goals/{goal_id}/trip)
Calls:     repositories (goal, event, step, work_session, lookup_cache), skills/trip_extras.py,
           integrations/places.py
Tested in: tests/unit/services/test_trip_service.py, tests/integration/test_trip_cache.py

Every number comes from an outside service or the user's own budget; the arithmetic is in the skill.
A part that can't be found (unknown place, forecast too far ahead, a currency without a rate) is left
out with a plain note: the page never guesses.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, timedelta
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import NotFoundError
from app.core.user_context import UserContext
from app.integrations.places import LookupStore, PlaceFinder, get_place_finder
from app.models.goal import PlanShape
from app.repositories import (
    event_repository,
    goal_repository,
    lookup_cache_repository,
    step_repository,
    work_session_repository,
)
from app.schemas.trip_schemas import TripDayOut, TripMoneyOut, TripOut, TripPinOut, TripWeatherOut
from app.services.plan_service import TRIP_DAY
from app.skills import trip_extras

logger = logging.getLogger(__name__)

FAR_NOTE = "The forecast appears about 16 days before each day."


class _DbLookups:
    """The shared cache (migration 0022) as integrations/places.LookupStore."""

    def __init__(self, ctx: UserContext) -> None:
        self._ctx = ctx

    def get(self, key: str, max_age: int) -> tuple[bool, Any]:
        cutoff = lookup_cache_repository.max_age_cutoff(self._ctx.now(), max_age)
        row = lookup_cache_repository.get_fresh(self._ctx.db, key, cutoff)
        return (False, None) if row is None else (True, row.value)

    def put(self, key: str, kind: str, value: Any) -> None:
        try:
            with self._ctx.db.begin_nested():  # a failed cache write never spoils the request
                lookup_cache_repository.put(self._ctx.db, key, kind, value)
        except SQLAlchemyError as error:
            logger.warning("Lookup cache write failed (%s)", type(error).__name__)


def is_trip(goal: Any) -> bool:
    return goal.plan_shape == PlanShape.ITINERARY or goal.area == "travel"


def trip_for(ctx: UserContext, goal_id: uuid.UUID, finder: PlaceFinder | None = None) -> TripOut | None:
    """The trip extras for one of my travel plans; None for other plans."""
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None:
        raise NotFoundError("Goal")
    if not is_trip(goal):
        return None
    finder = finder or get_place_finder()
    store: LookupStore | None = _DbLookups(ctx) if ctx.db is not None else None
    steps = step_repository.list_steps(ctx.db, goal_id)
    starts = work_session_repository.first_starts_by_step(ctx.db, goal_id)

    # the plan's own destination first; the title is the model's wording ("Luxury hotel booking plan")
    place = trip_extras.linked_destination(getattr(goal, "links", None)) or trip_extras.destination(
        goal.title
    )
    home = trip_extras.home_country(str(ctx.tz))
    centre = finder.geocode(place, store, home=home) if place else None
    pins: list[TripPinOut] = []
    if centre is not None:
        for step in steps:
            if len(pins) >= trip_extras.MAX_PINS:
                break
            spot = trip_extras.day_place(step.title, place)
            number = trip_extras.day_number(step.title)
            if number is None:
                continue
            country = centre.get("country_code")
            hit = finder.geocode(f"{spot}, {place}", store, within=country) if spot else None
            if hit is None or not _near(hit, centre):  # "Day 3: desert safari" names only a kind of sight
                kind = trip_extras.day_sight(step.title)
                hit = finder.find_sight(kind, place or "", store, within=country) if kind else None
                spot = hit["name"] if hit else None
            if hit is not None and spot and _near(hit, centre):
                pins.append(
                    TripPinOut(n=number, title=step.title, place=spot, lat=hit["lat"], lon=hit["lon"])
                )

    today = ctx.now().astimezone(ctx.tz).date()
    day_steps = [s for s in steps if trip_extras.day_number(s.title) is not None]
    dates = _trip_dates(ctx, goal, day_steps, starts)
    forecast: dict[str, Any] = {}
    # Open-Meteo counts its 16 days from TODAY IN UTC (user test, 01:15 IST = the day before in UTC).
    utc_today = ctx.now().astimezone(UTC).date()
    window = trip_extras.forecast_window([dates[s.id] for s in day_steps if s.id in dates], utc_today)
    if centre is not None and window is not None:
        forecast = finder.forecast(centre["lat"], centre["lon"], window[0], window[1], store) or {}
    days = []
    for step in day_steps:
        day = dates.get(step.id)
        weather = forecast.get(day.isoformat()) if day else None
        days.append(
            TripDayOut(
                position=step.position,
                title=step.title,
                date=day,
                weather=TripWeatherOut(**weather) if weather else None,
            )
        )
    missing = [d for d in days if d.weather is None and d.date is not None and d.date >= today]
    return TripOut(
        place=place,
        found=centre is not None,
        lat=centre["lat"] if centre else None,
        lon=centre["lon"] if centre else None,
        pins=pins,
        days=days,
        forecast_note=FAR_NOTE if missing and centre is not None else None,
        money=_money(finder, store, centre, goal.budget),
    )


def _trip_dates(ctx: UserContext, goal: Any, day_steps: list[Any], starts: dict[Any, Any]) -> dict[Any, date]:
    """The calendar date of each "Day N" card.

    An approved trip puts each day on the calendar as an all-day entry with the card's title, so that is
    the day's date (also after the user moves it); a missing one counts on from the others. Plans without
    such entries: an itinerary's sessions are ON the trip days; any other trip plan books preparation
    BEFORE the trip, and there Day N is the departure date (the plan's deadline) + N - 1.
    """
    numbers = {str(s.id): trip_extras.day_number(s.title) or 1 for s in day_steps}
    titles = [s.title for s in day_steps]
    entries = (
        event_repository.first_starts_by_title(ctx.db, ctx.user_id, titles, goal.deadline) if titles else {}
    )
    known = {str(s.id): entries[s.title].astimezone(ctx.tz).date() for s in day_steps if s.title in entries}
    if known:
        dates = trip_extras.days_from_known(numbers, known)
        return {s.id: dates[str(s.id)] for s in day_steps}
    if goal.plan_shape == PlanShape.ITINERARY and starts:
        return {s.id: starts[s.id].astimezone(ctx.tz).date() for s in day_steps if s.id in starts}
    due = goal.deadline.astimezone(ctx.tz)
    first = due.date()
    if day_steps and due.time() == TRIP_DAY[1]:  # due at the end of the trip's last day, not at departure
        first -= timedelta(days=max(numbers.values()) - 1)
    return {s.id: first + timedelta(days=(trip_extras.day_number(s.title) or 1) - 1) for s in day_steps}


def _near(hit: dict[str, Any], centre: dict[str, Any]) -> bool:
    """A day's place must be within ~2 degrees of the trip's place (no "Old Dubai" pinned in Texas)."""
    return abs(hit["lat"] - centre["lat"]) <= 2 and abs(hit["lon"] - centre["lon"]) <= 2


def _money(
    finder: PlaceFinder,
    store: LookupStore | None,
    centre: dict[str, Any] | None,
    budget: dict[str, Any] | None,
) -> TripMoneyOut | None:
    code = trip_extras.currency_for(centre.get("country_code")) if centre else None
    if code is None or code == "INR":
        return None
    rate = finder.rate(code, "INR", store)
    if rate is None:
        return None
    total = (budget or {}).get("total_inr")
    total_inr = int(total) if isinstance(total, int | float) and total > 0 else None
    return TripMoneyOut(
        code=code,
        inr_per_unit=rate["rate"],
        date=rate["date"],
        budget_inr=total_inr,
        budget_local=trip_extras.to_local(total_inr, rate["rate"]) if total_inr else None,
    )
