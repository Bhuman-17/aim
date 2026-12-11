"""
skills/care_rules.py: injury, saving and booking notes come from code, never from the model.
"""

from datetime import date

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
