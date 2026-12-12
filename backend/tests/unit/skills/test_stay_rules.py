"""
test_stay_rules.py — Hotel goals: when one is meant, only real hotel names, and the link for each.

Tests: app/skills/stay_rules.py
"""

from __future__ import annotations

from app.skills.budget import inr_range
from app.skills.stay_rules import (
    BUDGET_QUESTION,
    hotel_name_links,
    hotel_query,
    is_stay,
    names_rule,
    real_names,
)

PAGES = [
    {
        "title": "10 Best Luxury Hotels in Bangalore",
        "snippet": "1. The Leela Palace Bengaluru, Old Airport Road. 2. Taj West End. 3. ITC Gardenia.",
    },
    {"title": "The Oberoi, Bengaluru | Official site", "snippet": "Rooms and dining on MG Road."},
]


def test_a_stay_is_a_travel_goal_about_a_place_to_stay() -> None:
    assert is_stay(["Book a luxury hotel in Bangalore"], ["travel"])
    assert not is_stay(["4 days in Goa with friends"], ["travel"])
    assert not is_stay(["Crack the hotel management entrance exam"], ["exam"])


def test_only_names_written_in_the_results_are_kept() -> None:
    names = [
        "The Leela Palace Bengaluru",
        "Taj West End",
        "ITC Gardenia",
        "Grand Invented Palace",  # not in any result
        "Luxury Hotels in Bangalore",  # a list, not a hotel
        "taj west end",
    ]
    assert real_names(names, PAGES, "Bangalore") == [
        "The Leela Palace Bengaluru",
        "Taj West End",
        "ITC Gardenia",
    ]


def test_fewer_than_three_real_names_is_no_shortlist() -> None:
    assert real_names(["Taj West End", "ITC Gardenia"], PAGES, "Bangalore") == []
    assert "name no hotel" in names_rule([])


def test_each_hotel_links_to_a_booking_search_on_the_users_dates() -> None:
    values = {"destination": "Bangalore", "fixed_date": "2026-12-26", "end_date": "2026-12-27"}
    (link,) = hotel_name_links(["Taj West End"], values)
    assert link.kind == "hotel" and link.label == "Taj West End"
    (one_night,) = hotel_name_links(["Taj West End"], {"fixed_date": "2026-12-26", "guests": "1"})
    assert "checkout=2026-12-27" in one_night.url and "group_adults=1" in one_night.url
    assert "ss=Taj+West+End%2C+Bangalore" in link.url and "checkin=2026-12-26" in link.url


def test_the_search_names_the_city_and_the_budget_options_are_readable() -> None:
    assert hotel_query({"destination": "Pune"}, ["a luxury hotel"]) == "best luxury hotels in Pune names list"
    assert hotel_query({}, ["a hotel"]) is None
    amounts = [inr_range(o["value"]) for o in BUDGET_QUESTION["options"]]
    assert amounts == [(3000, 3000), (3000, 7000), (7000, 15000), (15000, 15000)]
