"""
test_memory_rules.py — Health details are never stored unless the user explicitly asks.

Called by: pytest
Calls:     app/skills/memory_rules.py
Tested in: (this file)
"""

from __future__ import annotations

from app.skills.memory_rules import FactProposal, accept, clean_key


def test_ordinary_fact_is_kept_with_a_clean_key() -> None:
    fact = accept(FactProposal("Home City", " Pune ", "home"), "I live in Pune")
    assert fact == FactProposal("home_city", "Pune", "home")


def test_health_fact_is_dropped_without_an_explicit_ask() -> None:
    message = "Plan my meals for the week, I have diabetes"
    assert accept(FactProposal("condition", "diabetes", "health"), message) is None
    # mislabelled by the model: the health word still catches it
    assert accept(FactProposal("diet_note", "type 2 diabetic, low sugar", "preference"), message) is None


def test_health_fact_is_kept_when_the_user_asks_to_remember_it() -> None:
    fact = accept(FactProposal("condition", "asthma", "other"), "Please remember that I have asthma")
    assert fact == FactProposal("condition", "asthma", "health")


def test_bad_keys_and_empty_values_are_refused() -> None:
    assert accept(FactProposal("!!!", "x", "other"), "m") is None
    assert accept(FactProposal("city", "   ", "home"), "m") is None
    assert accept(FactProposal("x", "y", "made_up"), "m") == FactProposal("x", "y", "other")
    assert clean_key("9lives") is None


def test_saved_home_city_answers_the_departure_question() -> None:
    from app.skills.memory_rules import already_known, remembered_facts

    assert remembered_facts({"home_city": "Pune"}, {}) == {"origin": "Pune"}
    assert remembered_facts({"home_city": "Pune"}, {"origin": "Mumbai"}) == {}  # what the user said wins
    assert already_known("Where will you depart from?", {"origin": "Pune"})
    assert already_known("Which city are you travelling from?", {"origin": "Pune"})
    assert not already_known("Where would you like to stay?", {"origin": "Pune"})
    assert not already_known("Where will you depart from?", {})
