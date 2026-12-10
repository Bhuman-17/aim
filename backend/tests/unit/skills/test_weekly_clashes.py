"""
skills/weekly_clashes.py: a weekly commitment inside the plan's fixed dates is named, with its dates.
"""

from datetime import date

from app.skills.weekly_clashes import weekly_clashes


def test_a_saturday_mock_inside_the_trip_is_flagged():
    # G042: Goa 20-25 Jan 2027, GATE mock test series every Saturday
    facts = {"destination": "Goa", "mock_test_series": "every Saturday"}
    (clash,) = weekly_clashes(facts, date(2027, 1, 20), date(2027, 1, 25))
    assert clash.startswith(
        "Clash: your mock test series is every Saturday, and Sat 23 Jan falls in these dates."
    )
    assert "do it online" in clash


def test_no_clash_outside_the_dates_or_without_dates():
    facts = {"constraint": "gym on Sundays"}
    assert weekly_clashes(facts, date(2027, 1, 18), date(2027, 1, 22)) == []  # Mon-Fri
    assert weekly_clashes(facts, None, None) == []
    assert weekly_clashes(facts, date(2027, 1, 1), date(2027, 6, 1)) == []  # long plans: not a trip
    (clash,) = weekly_clashes(facts, date(2027, 1, 22), date(2027, 1, 25))
    assert "Sun 24 Jan" in clash
