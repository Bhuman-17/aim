"""
test_fact_display.py — The "Here's what I picked up" chips read like a person wrote them: proper case,
known short forms in capitals, dates as days, and the user's own capitals kept.

Tests: app/skills/fact_display.py
"""

from app.skills.fact_display import proper_value


def test_lower_case_values_get_proper_case() -> None:
    assert proper_value("bangalore") == "Bangalore"
    assert (
        proper_value("luxury, wi-fi, breakfast, parking and pool")
        == "Luxury, Wi-Fi, Breakfast, Parking and pool"
    )
    assert proper_value("aws solutions architect study") == "AWS solutions architect study"
    assert proper_value("subah 6 baje") == "Subah 6 baje"


def test_the_users_own_capitals_numbers_and_dates() -> None:
    assert proper_value("McLeod Ganj") == "McLeod Ganj"  # already cased: left alone
    assert proper_value("2 guests") == "2 guests"
    assert proper_value("10-20k total") == "10-20k total"
    assert proper_value("2026-12-23") == "Wed 23 Dec 2026"
    assert proper_value("  ") == ""
