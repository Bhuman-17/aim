"""
test_trip_extras.py — The trip place, day places, forecast window, currency table and conversion.

Tests: app/skills/trip_extras.py
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.skills import trip_extras as t


@pytest.mark.parametrize(
    ("title", "place"),
    [
        ("Dubai luxury trip", "Dubai"),
        ("Trip to Goa for 5 days", "Goa"),
        ("4 days in Jaipur with parents", "Jaipur"),
        ("Honeymoon to Bali in December", "Bali"),
        ("Family holiday to Kerala", "Kerala"),
        ("Visit Paris", "Paris"),
        ("Manali weekend getaway", "Manali"),
    ],
)
def test_destination_reads_the_place_from_the_title(title: str, place: str) -> None:
    assert t.destination(title) == place


def test_destination_is_none_when_nothing_is_left() -> None:
    assert t.destination("Trip for 5 days") is None


@pytest.mark.parametrize(
    ("title", "place"),
    [
        ("Day 2: Burj Khalifa at sunset + Dubai Mall", "Burj Khalifa"),
        ("Day 1 - Arrive · Dubai Marina evening walk", "Dubai Marina"),
        ("Day 4: Old Dubai, souks and abra ride", "Old Dubai"),
        ("Day 3: Sunset at Al Qudra Lakes", "Al Qudra Lakes"),
    ],
)
def test_day_place_takes_the_first_place_of_a_day_card(title: str, place: str) -> None:
    assert t.day_place(title) == place


@pytest.mark.parametrize(
    "title",
    [
        "Book flights",
        "Apply for visa",
        "Day 6: Rest",
        "Day 7: Fly home",
        "Day 2: Views and waterfront Dubai",  # seen in the user test: "Views" is not a place
        "Day 3: Desert day with a premium outlook",
        "Day 4: Last sights, shopping, and departure",
        "Day 1: Arrive in Dubai and keep it light",  # only the trip's own city
        "Day 3: Private desert safari and dinner",
    ],
)
def test_day_place_is_none_for_other_steps_and_unnamed_days(title: str) -> None:
    assert t.day_place(title, "Dubai") is None


def test_forecast_window_keeps_only_the_next_16_days() -> None:
    today = date(2026, 12, 12)
    days = [
        today - timedelta(days=1),
        today + timedelta(days=3),
        today + timedelta(days=15),
        today + timedelta(days=16),
    ]
    assert t.forecast_window(days, today) == (today + timedelta(days=3), today + timedelta(days=15))
    assert t.forecast_window([today + timedelta(days=30)], today) is None
    assert t.forecast_window([], today) is None


def test_currency_table() -> None:
    assert t.currency_for("ae") == "AED"
    assert t.currency_for("TH") == "THB"
    assert t.currency_for("fr") == "EUR"
    assert t.currency_for("zz") is None
    assert t.currency_for(None) is None


def test_to_local_rounds_to_whole_units() -> None:
    assert t.to_local(286_000, 22.9) == 12_489
    assert t.to_local(0, 25.0) == 0
    with pytest.raises(ValueError):
        t.to_local(100, 0)


def test_day_number() -> None:
    assert t.day_number("Day 12: Kyoto") == 12
    assert t.day_number("Book flights") is None
