"""
test_chat_title.py — Chat titles: sentence case, ≤ 40 characters, names kept, dates from the user's facts.

Called by: pytest.  Calls: app/skills/chat_title.py.  Tested in: this file.
"""

from __future__ import annotations

from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from app.skills.chat_title import (
    FALLBACK,
    MAX_TITLE,
    clean_user_title,
    date_range,
    from_message,
    from_plan,
    parse_day,
)


def test_plan_title_with_dates_like_the_example() -> None:
    title = from_plan(
        "Dubai Family Trip", date(2026, 12, 25), date(2026, 12, 31), "Plan a family trip to Dubai"
    )
    assert title == "Dubai family trip, 25–31 Dec"


def test_acronyms_and_numbers_keep_their_case() -> None:
    assert from_plan("Crack GATE CSE 2027 Prep Plan") == "Crack GATE CSE 2027 prep plan"
    assert from_plan("Beginner Couch To 5K") == "Beginner couch to 5K"


def test_dates_across_months_and_deadline_only() -> None:
    assert date_range(date(2026, 12, 28), date(2027, 1, 3)) == "28 Dec – 3 Jan"
    assert date_range(None, date(2027, 2, 14)) == "by 14 Feb"
    assert date_range(date(2026, 12, 25), None) == "25 Dec"
    assert date_range(None, None) == ""


def test_message_title_is_cut_at_a_word() -> None:
    title = from_message("i want to plan a really long family trip to Dubai with my grandparents!!")
    assert len(title) <= MAX_TITLE and title.endswith("…")
    assert title.startswith("I want to plan a really long family")
    assert from_message("   ") == FALLBACK


def test_long_goal_titles_still_show_the_dates() -> None:
    title = from_plan(
        "A Very Long Wedding Planning Checklist For Priya", date(2027, 2, 1), date(2027, 2, 3), "Priya"
    )
    assert title.endswith(", 1–3 Feb") and len(title) <= MAX_TITLE


@given(st.text(max_size=300))
def test_titles_never_pass_the_limit(text: str) -> None:
    assert 0 < len(from_message(text)) <= MAX_TITLE
    assert 0 < len(from_plan(text, date(2026, 1, 1), date(2026, 1, 9))) <= MAX_TITLE


def test_user_renames_and_dates() -> None:
    assert clean_user_title("  My   trip ") == "My trip"
    assert clean_user_title("  ") is None
    assert parse_day("2026-12-25") == date(2026, 12, 25)
    assert parse_day("next week") is None and parse_day(None) is None
