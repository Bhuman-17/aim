"""
test_display_name.py — Emails and "+tags" are never used as a name; real names are tidied.

Called by: pytest.  Calls: app/skills/display_name.py.  Tested in: this file.
"""

from __future__ import annotations

import pytest

from app.skills.display_name import MAX_NAME, clean_name, pick_name, teammate_name


@pytest.mark.parametrize(
    "value",
    [
        "jane@example.com",
        "jane+aim@example.com",
        "jane+aim",
        "mailto:jane",
        "",
        "   ",
        "1234",
        None,
        42,
        "x" * (MAX_NAME + 1),
    ],
)
def test_not_a_name(value: object) -> None:
    assert clean_name(value) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [("  Priya   Sharma ", "Priya Sharma"), ("O'Neil", "O'Neil"), ("José", "José"), ("R2", "R2")],
)
def test_real_names_are_tidied(value: str, expected: str) -> None:
    assert clean_name(value) == expected


def test_pick_name_skips_email_claims_in_order() -> None:
    assert pick_name("jane+aim@example.com", "Jane", "janie") == "Jane"
    assert pick_name("jane@example.com", None, "janie") == "janie"
    assert pick_name("jane@example.com", "", "jane+aim") is None
    assert pick_name() is None


def test_teammates_never_see_an_email() -> None:
    assert teammate_name("bob@example.com") == "Teammate"
    assert teammate_name(None) == "Teammate"
    assert teammate_name(" Bob ") == "Bob"
