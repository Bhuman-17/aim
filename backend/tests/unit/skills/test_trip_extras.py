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
        ("Book a Luxury Hotel in Bangalore", "Bangalore"),
        ("Book a hotel in Bengaluru for 2 nights", "Bengaluru"),
        ("Goa hotel booking", "Goa"),
        ("Find a budget stay in Pune", "Pune"),
        ("Luxury hotel booking plan for Bangalore", "Bangalore"),
        ("Fly to Goa", "Goa"),
        ("Goa in December", "Goa"),
        ("Goa in 3 days", "Goa"),
    ],
)
def test_destination_reads_the_place_from_the_title(title: str, place: str) -> None:
    assert t.destination(title) == place


def test_destination_is_none_when_nothing_is_left() -> None:
    assert t.destination("Trip for 5 days") is None
    assert t.destination("Relaxing weekend plan") is None
    assert t.destination("Book a luxury hotel") is None  # never looked up: "Book Hotel" is in Leipzig
    assert t.destination("Book a hotel in December") is None


def test_the_plans_own_hotel_link_names_the_destination() -> None:
    url = "https://www.booking.com/searchresults.html?ss=Bangalore&checkin=2026-12-26"
    named = {"kind": "hotel", "source": "search: hotels", "url": url.replace("Bangalore", "Taj+West+End")}
    city = {"kind": "hotel", "source": "template", "url": url}
    assert t.linked_destination([named, city]) == "Bangalore"
    assert t.linked_destination([named]) is None and t.linked_destination(None) is None


def test_home_country_comes_from_the_users_clock() -> None:
    assert t.home_country("Asia/Kolkata") == "in"
    assert t.home_country("Europe/Berlin") is None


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


def test_trip_days_go_on_their_real_dates_and_prep_steps_do_not():
    # golden G001 "Dubai from 25 to 31 December": Day 1 is 25 Dec, not a session today (day run item 6)
    steps = [(1, "Apply for the UAE visa"), (2, "Day 1: arrive, Dubai Marina"), (3, "Day 2 - Old Dubai")]
    assert t.trip_day_dates(steps, date(2026, 12, 25)) == {2: date(2026, 12, 25), 3: date(2026, 12, 26)}
    # a day number past the trip's last date is not placed; days repeat-free
    many = [(1, "Day 1: arrive"), (2, "Day 9: extra"), (3, "Day 1: again")]
    assert t.trip_day_dates(many, date(2027, 1, 2), date(2027, 1, 6)) == {1: date(2027, 1, 2)}


@pytest.mark.parametrize(
    ("title", "kind"),
    [
        ("Day 3: Private desert safari and dinner", "desert safari"),
        ("Day 2: Beaches and cafes", "beach"),
        ("Day 6: Rest", None),
        ("Day 7: Fly home", None),
        ("Book a desert safari", None),  # prep work, not a day
    ],
)
def test_day_sight_is_the_kind_of_sight_when_no_place_is_named(title: str, kind: str | None) -> None:
    assert t.day_sight(title) == kind


def test_days_count_on_from_a_known_day() -> None:
    first = date(2026, 12, 22)
    numbers = {"a": 1, "b": 2, "c": 3}
    whole = {"a": first, "b": first + timedelta(days=1), "c": first + timedelta(days=2)}
    assert t.days_from_known(numbers, {"b": whole["b"]}) == whole
    assert t.days_from_known(numbers, {}) == {}
