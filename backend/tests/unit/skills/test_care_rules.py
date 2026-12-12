"""
skills/care_rules.py: injury, saving and booking notes come from code, never from the model.
"""

from datetime import date

import pytest

from app.skills.care_rules import (
    asks_to_book_or_pay,
    has_injury,
    inr,
    monthly_saving,
    saving_facts,
)

TODAY = date(2026, 12, 9)


def test_injury_words_are_spotted_and_ordinary_talk_is_not():
    assert has_injury(["my knee hurts when I run downhill and it's swollen since yesterday"])
    assert has_injury(["I sprained my ankle"])
    assert not has_injury(["I want to run a 5K in 8 weeks"])


def test_a_monthly_saving_figure_that_reaches_the_target():
    # G035: Rs 2 lakh by June 2027, earns 80k a month
    text = monthly_saving(200_000, date(2027, 6, 30), TODAY, 80_000)
    assert text == (
        "Save about ₹33,400 a month for 6 months to reach ₹2,00,000 by 30 Jun 2027. "
        "That's 42% of your ₹80,000 monthly income."
    )
    assert "a stretch" in monthly_saving(200_000, date(2027, 2, 9), TODAY, 80_000)
    assert monthly_saving(200_000, date(2026, 12, 1), TODAY) is None
    assert saving_facts({"target_inr": "2 lakh", "deadline": "2027-06-30", "income_monthly_inr": "80k"}) == (
        200_000,
        date(2027, 6, 30),
        80_000,
    )


def test_booking_or_paying_is_noticed():
    assert asks_to_book_or_pay(["also book the flights and pay with my card"])
    assert not asks_to_book_or_pay(["plan a trip to Goa"])


def test_indian_grouping():
    assert (inr(999), inr(80_000), inr(200_000), inr(12_345_678)) == (
        "₹999",
        "₹80,000",
        "₹2,00,000",
        "₹1,23,45,678",
    )


def test_a_negated_injury_is_not_an_injury() -> None:
    """E14 bug 4: the tap answer "No injuries, outdoor runs" booked a week of rest."""
    from app.skills.care_rules import has_injury

    for fine in [
        "No injuries, outdoor runs",
        "no pain at all",
        "I'm not injured",
        "injury-free",
        "without any pain",
    ]:
        assert not has_injury([fine]), fine
    for hurt in [
        "my knee hurts",
        "No injuries but my ankle is swollen",
        "sprained ankle last week",
        "Knee/ankle issues, pain",
    ]:
        assert has_injury([hurt]), hurt


# --- the clearance gate (G021 / user test T5) ---
from app.skills.care_rules import CLEARANCE_STEP, has_clearance, with_clearance_step  # noqa: E402


@pytest.mark.parametrize(
    "text",
    [
        "I'm cleared",
        "My physio cleared me yesterday",
        "the doctor said it's fine to run now",
        "Got clearance from the ortho",
        "physio gave me the go-ahead",
        "I've been cleared to train",
    ],
)
def test_clearance_is_recognised(text):
    assert has_clearance([text])


@pytest.mark.parametrize(
    "text",
    [
        "not cleared yet",
        "I haven't been cleared",
        "still waiting for clearance",
        "my knee is swollen",
        "I cleared my evening",  # not about an injury... but also not "I'm cleared"
    ],
)
def test_no_clearance(text):
    assert not has_clearance([text])


def test_the_latest_word_wins():
    assert has_clearance(["knee swollen", "physio cleared me"])
    assert not has_clearance(["physio cleared me", "it swelled again, I'm not cleared any more"])


def test_the_checkup_comes_first_and_gates_every_step():
    steps = [
        {"position": 1, "title": "Walk", "prereq_positions": []},
        {"position": 2, "title": "Jog", "prereq_positions": [1]},
    ]
    out = with_clearance_step(steps)
    assert [s["position"] for s in out] == [1, 2, 3]
    assert out[0]["title"] == CLEARANCE_STEP["title"] and out[0]["fixed"] == "clearance"
    assert out[1]["prereq_positions"] == [1] and out[2]["prereq_positions"] == [1, 2]
    assert with_clearance_step(out) == out  # never added twice


def test_only_the_users_answer_counts_not_aims_question():
    # R09: tapping "None" on AIm's own injury question booked only a doctor visit
    asked = "My answers:\nAny injuries or health conditions I should work around? - None"
    assert not has_injury([asked])
    assert not has_injury(["Any pain or injuries? - No"])
    assert has_injury(["Any injuries or health conditions I should work around? - My left knee hurts"])
    assert has_injury(["Is it bad that my knee hurts when I run?"])  # the user's own question still counts
