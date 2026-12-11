"""
test_busy_time.py — A busy time from the chat: valid blocks, "all day", and each friendly refusal.

Tests: app/skills/busy_time.py
"""

from datetime import date, time

import pytest

from app.skills.busy_time import BusyTimeError, check

TODAY = date(2026, 12, 12)


def test_a_normal_block() -> None:
    assert check("2026-12-13", "09:00", "19:00", False, TODAY) == (date(2026, 12, 13), time(9), time(19))
    assert check("2026-12-12", "9:30", "10:15", False, TODAY) == (TODAY, time(9, 30), time(10, 15))


def test_all_day_without_times_is_the_whole_day() -> None:
    assert check("2026-12-13", None, None, True, TODAY) == (date(2026, 12, 13), time(0), time(23, 59))
    assert check("2026-12-13", "10:00", "12:00", True, TODAY)[1:] == (time(10), time(12))  # times win


@pytest.mark.parametrize(
    ("day", "start", "end", "all_day", "says"),
    [
        ("2026-12-11", "09:00", "10:00", False, "already passed"),
        ("next week", "09:00", "10:00", False, "Which day"),
        ("2026-12-13", None, None, False, "What time"),
        ("2026-12-13", "09:00", None, False, "start and end"),
        ("2026-12-13", "19:00", "09:00", False, "after the start"),
        ("2026-12-13", "25:00", "26:00", False, "couldn't read"),
    ],
)
def test_refusals(day: str, start: str | None, end: str | None, all_day: bool, says: str) -> None:
    with pytest.raises(BusyTimeError, match=says):
        check(day, start, end, all_day, TODAY)
