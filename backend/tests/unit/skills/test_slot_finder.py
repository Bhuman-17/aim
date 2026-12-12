"""Tests for skills/slot_finder.py."""

from datetime import datetime, time

from app.skills.slot_finder import DayWindow, find_free_slots, total_free_minutes
from app.skills.time_block import TimeBlock

MONDAY = datetime(2026, 12, 7)


def at(hour: int, minute: int = 0, day: int = 0) -> datetime:
    return MONDAY.replace(day=MONDAY.day + day, hour=hour, minute=minute)


def test_gaps_between_busy_blocks():
    busy = [TimeBlock(at(9), at(18)), TimeBlock(at(20), at(21))]
    slots = find_free_slots(busy, at(0), at(23, 59), DayWindow(time(7), time(23)), now=at(0))
    assert slots == [TimeBlock(at(7), at(9)), TimeBlock(at(18), at(20)), TimeBlock(at(21), at(23))]


def test_never_returns_time_that_has_passed():
    # 15:20 now -> earliest 15:50 -> the next quarter hour: 16:00 (production 12 Dec: nothing "in 3 minutes")
    slots = find_free_slots([], at(0), at(23), DayWindow(time(7), time(23)), now=at(15, 20))
    assert slots[0].start == at(16, 0)


def test_slots_start_and_end_on_quarter_hours():
    busy = [TimeBlock(at(9), at(10, 20)), TimeBlock(at(12, 50), at(14))]
    slots = find_free_slots(busy, at(0), at(23), DayWindow(time(7), time(15)), now=at(0))
    assert [(s.start, s.end) for s in slots] == [
        (at(7), at(9)),
        (at(10, 30), at(12, 45)),
        (at(14), at(15)),
    ]


def test_earliest_start_rounding():
    from app.skills.slot_finder import earliest_start, round_up

    assert earliest_start(at(15, 0)) == at(15, 30)
    assert earliest_start(at(15, 1)) == at(15, 45)
    assert round_up(at(10, 15)) == at(10, 15)
    assert round_up(at(10, 15).replace(second=5)) == at(10, 30)


def test_skips_days_off_and_short_gaps():
    window = DayWindow(time(7), time(23), weekdays=frozenset({0}))  # Mondays only
    busy = [TimeBlock(at(7, 20), at(23))]  # leaves a 20-minute gap
    slots = find_free_slots(busy, at(0), at(23, day=2), window, now=at(0), min_minutes=30)
    assert slots == []


def test_overlapping_busy_blocks_are_merged():
    busy = [TimeBlock(at(10), at(12)), TimeBlock(at(11), at(13))]
    slots = find_free_slots(busy, at(0), at(23), DayWindow(time(9), time(15)), now=at(0))
    assert slots == [TimeBlock(at(9), at(10)), TimeBlock(at(13), at(15))]
    assert total_free_minutes(slots) == 180
