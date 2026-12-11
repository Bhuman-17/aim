"""test_assumptions.py — "I assumed..." chips: memory first (unless the message said it), then defaults."""

from app.skills.assumptions import build, edits


def test_chips_from_memory_and_defaults():
    chips = build({"home_city": "Pune", "diet": "vegetarian", "allergy": "nuts"}, {}, {"weeks": "4"})
    assert [(c["key"], c["value"], c["source"]) for c in chips] == [
        ("origin", "Pune", "memory"),
        ("diet", "vegetarian", "memory"),
        ("weeks", "4", "default"),
    ]  # health details (allergy) are never shown as chips


def test_what_the_message_said_is_not_assumed():
    assert build({"home_city": "Pune"}, {"origin": "Delhi"}, {}) == []


def test_only_known_non_blank_edits_count():
    chips = build({"home_city": "Pune"}, {}, {})
    assert edits({"assumed_origin": " Mumbai ", "assumed_budget": "1", "q1": "x"}, chips) == {
        "origin": "Mumbai"
    }
    assert edits({"assumed_origin": "  "}, chips) == {}
