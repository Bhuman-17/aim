"""skills/photo_query.py: only "Day N" steps get a photo search, made of the place and the day's theme."""

from app.skills.photo_query import day_photo_query


def test_day_steps_get_place_and_theme():
    assert day_photo_query("Dubai", "Day 2: Old Dubai and the souks") == "Dubai Old Dubai souks"
    assert day_photo_query("Goa", "Day 1 - Arrive, beach walk at Baga") == "Goa beach walk at Baga"
    assert day_photo_query("Jaipur", "day 3) Amber Fort & Jal Mahal") == "Jaipur Amber Fort Jal Mahal"


def test_other_steps_get_none():
    assert day_photo_query("Dubai", "Book flights") is None
    assert day_photo_query("Dubai", "Daytime checklist") is None
