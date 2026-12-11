"""
trip_schemas.py — The trip extras on a travel plan's page: map pins, weather per day, local money.

Called by: api/routes/goal_routes.py, services/trip_service.py
Calls:     pydantic
Tested in: tests/unit/services/test_trip_service.py, tests/integration/test_trip_cache.py
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class TripPinOut(BaseModel):
    n: int  # the day number shown on the pin
    title: str
    place: str
    lat: float
    lon: float


class TripWeatherOut(BaseModel):
    max: int  # °C, Open-Meteo
    min: int
    rain: int | None  # chance of rain, %


class TripDayOut(BaseModel):
    position: int
    title: str
    date: date | None
    weather: TripWeatherOut | None


class TripMoneyOut(BaseModel):
    code: str  # local currency, ISO 4217
    inr_per_unit: float  # Frankfurter, on `date`
    date: date
    budget_inr: int | None  # the plan's budget (the user's own number)
    budget_local: int | None


class TripOut(BaseModel):
    place: str | None  # what was looked up ("Dubai")
    found: bool  # OpenStreetMap knew the place
    lat: float | None
    lon: float | None
    pins: list[TripPinOut]
    days: list[TripDayOut]
    forecast_note: str | None  # why some days have no weather yet
    money: TripMoneyOut | None
