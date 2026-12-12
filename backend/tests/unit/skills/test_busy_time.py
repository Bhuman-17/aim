"""
test_busy_time.py — A busy time from the chat: valid blocks, "all day", and each friendly refusal.

Tests: app/skills/busy_time.py
"""

from datetime import date, time

import pytest

from app.skills.busy_time import Block, BusyTimeError, check, overlap_fixes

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
        ("2026-12-13", "19:00", "09:00", False, "after the start"),
        ("2026-12-13", "25:00", "26:00", False, "25:00 isn't a real time"),
        ("2026-12-13", "9ish", "10:00", False, "couldn't read"),
    ],
)
def test_refusals(day: str, start: str | None, end: str | None, all_day: bool, says: str) -> None:
    with pytest.raises(BusyTimeError, match=says):
        check(day, start, end, all_day, TODAY)


def test_a_start_time_alone_is_a_short_block() -> None:
    # "call mom at 9 pm": a 30-minute block, which the reply shows, instead of a question
    assert check("2026-12-13", "21:00", None, False, TODAY)[1:] == (time(21), time(21, 30))
    assert check("2026-12-13", "23:45", None, False, TODAY)[1:] == (time(23, 45), time(23, 59))
    with pytest.raises(BusyTimeError, match="start and end"):
        check("2026-12-13", None, "10:00", False, TODAY)


def test_an_impossible_clock_time_gets_a_real_time_offered() -> None:
    # golden G057: "call mom at 25:00" -> 25:00 is 1 am the next day; 23:00 is the latest real time today
    with pytest.raises(BusyTimeError) as error:
        check("2026-12-13", "25:00", "25:30", False, TODAY)
    assert "25:00 isn't a real time" in str(error.value)
    assert "01:00 on Mon 14 Dec" in str(error.value)
    with pytest.raises(BusyTimeError, match="24:30 isn't a real time"):
        check("2026-12-13", "09:00", "24:30", False, TODAY)


def test_overlapping_blocks_keep_the_first_and_offer_the_next_free_time_for_the_other() -> None:
    day = date(2026, 12, 13)
    meeting = Block("Meeting", day, time(10), time(11))
    gym = Block("Gym", day, time(10, 30), time(11, 30))
    lunch = Block("Lunch", day, time(13), time(14))
    keep, moved = overlap_fixes([gym, meeting, lunch])
    assert keep == [meeting, lunch]  # in time order; the first one said stays
    assert moved == [(gym, meeting, Block("Gym", day, time(11), time(12)))]  # same length, right after
    # on different days nothing overlaps
    other = Block("Gym", date(2026, 12, 14), time(10, 30), time(11, 30))
    assert overlap_fixes([meeting, other]) == ([meeting, other], [])


def test_a_fix_that_would_cross_midnight_or_hit_another_block_moves_on() -> None:
    day = date(2026, 12, 13)
    late = Block("Call", day, time(22, 30), time(23, 30))
    clash = Block("Party", day, time(22), time(23, 30))
    keep, moved = overlap_fixes([clash, late])
    assert keep == [clash] and moved[0][2] is None  # no room before midnight: ask for a time instead
    a = Block("A", day, time(10), time(11))
    b = Block("B", day, time(11), time(12))
    c = Block("C", day, time(10, 30), time(11))
    keep, moved = overlap_fixes([a, b, c])
    assert keep == [a, b] and moved[0][2] == Block("C", day, time(12), time(12, 30))


def test_the_offered_time_also_misses_what_is_already_in_the_calendar() -> None:
    """Reviewer R05: the call was offered 17:00 inside the office block already in the calendar."""
    day = date(2026, 12, 11)
    office = Block("Office", day, time(9, 30), time(18))
    review = Block("Review", day, time(16), time(17))
    call = Block("Call", day, time(16, 30), time(17))
    keep, moved = overlap_fixes([review, call], [office])
    assert keep == [review]
    assert moved == [
        (call, review, Block("Call", day, time(18), time(18, 30)))
    ]  # after the office, not 17:00
    other_day = Block("Office", date(2026, 12, 12), time(9, 30), time(18))
    assert overlap_fixes([review, call], [other_day])[1][0][2] == Block("Call", day, time(17), time(17, 30))


def test_minutes_past_59_offer_the_real_time():
    # R06: "7:75 pm" (19:75) got "I couldn't read 19:75" and no time offered
    from app.skills.busy_time import BusyTimeError, parse_hhmm

    with pytest.raises(BusyTimeError) as error:
        parse_hhmm("19:75")
    assert "19:75 isn't a real time" in str(error.value)
    assert "20:15" in str(error.value)


def test_two_held_back_blocks_are_never_offered_the_same_time() -> None:
    day = date(2026, 12, 13)
    a = Block("A", day, time(10), time(11))
    b = Block("B", day, time(10, 30), time(11, 30))
    c = Block("C", day, time(10, 45), time(11, 45))
    _, moved = overlap_fixes([a, b, c])
    assert [fix for _, _, fix in moved] == [
        Block("B", day, time(11), time(12)),
        Block("C", day, time(12), time(13)),
    ]
