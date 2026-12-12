"""
test_trip_budget.py — Rough minimum trip budgets from the fixed table, and the kind, honest note when the
user's budget can't cover the trip or is tight (golden G052, G053, G054).

Tests: app/skills/trip_budget.py
"""

from app.skills.trip_budget import budget_note, minimum, region_of


def test_regions_come_from_the_fixed_list():
    assert region_of("Dubai") == "uae"
    assert region_of("goa") == "india"
    assert region_of("Paris, France") == "europe"
    assert region_of("Atlantis") is None  # unknown: no number is made up


def test_the_minimum_adds_return_travel_and_daily_costs_per_person():
    dubai = minimum("Dubai", "Mumbai", days=3, people=1)
    assert dubai is not None and dubai.travel_inr == 18_000 and dubai.daily_inr == 6_000
    assert dubai.total_inr == 18_000 + 3 * 6_000
    goa = minimum("Goa", "Pune", days=3, people=2)
    assert goa is not None and goa.total_inr == 2 * (1_000 + 3 * 1_500)  # sleeper train/bus, hostels
    assert minimum("Atlantis", "Mumbai", 3, 1) is None


def test_a_budget_that_cannot_cover_the_trip_gets_a_realistic_minimum_and_options():
    # G053 "3-day Dubai trip from Mumbai, budget 1 rupee"
    note = budget_note("Dubai", "Mumbai", days=3, people=1, budget=(1, 1), style="")
    assert note is not None and note.label == "unrealistic"
    assert "₹1 won't cover 3 days in Dubai" in note.text
    assert "roughly ₹36,000" in note.text
    assert "closer to home" in note.text and "saving plan" in note.text


def test_a_tight_domestic_budget_gets_honest_tips():
    # G054 "Goa trip for 2, budget ₹5000 total": short of the minimum, with how to get closest
    note = budget_note("Goa", None, days=None, people=2, budget=(5_000, 5_000), style="")
    assert note is not None and note.label == "unrealistic"
    assert "I assumed 3 days" in note.text
    assert "sleeper train or bus" in note.text and "hostel" in note.text
    # just above the minimum: tight, with the same tips, and no "won't cover"
    tight = budget_note("Goa", "Pune", days=3, people=2, budget=(12_000, 12_000), style="")
    assert tight is not None and tight.label == "at_risk" and "won't cover" not in tight.text
    assert "sleeper train or bus" in tight.text
    assert budget_note("Goa", "Pune", days=3, people=2, budget=(40_000, 40_000), style="") is None


def test_luxury_is_checked_per_room_night():
    # G052 "luxury hotel with a pool for 2 in Bangalore, 10-20k in total" (1 night assumed)
    note = budget_note(
        "Bangalore", "Pune", days=None, people=2, budget=(10_000, 20_000), style="luxury", nights=1
    )
    assert note is not None and note.label == "at_risk"
    assert "₹12,000 a night" in note.text and "upper-midscale" in note.text
    assert budget_note("Bangalore", "Pune", None, 2, (30_000, 40_000), "luxury", nights=1) is None


def test_a_place_the_model_labels_as_in_india_uses_the_india_floors():
    # R02: "Pondicherry from Chennai, ₹800 for 2, one night" was called realistic: the town isn't listed
    from app.skills.trip_budget import region_of

    assert region_of("Pondicherry") is None
    assert region_of("Pondicherry", country="India") == "india"
    note = budget_note("Pondicherry", "Chennai", 2, 2, (800, 800), "", 1, country="India")
    assert note is not None and "realistic minimum" in note.text
