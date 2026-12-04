"""Tests for skills/recurrence.py."""

from datetime import datetime

import pytest

from app.skills.recurrence import expand_occurrences, is_occurrence, move_series
from app.skills.time_block import TimeBlock

MONDAY = datetime(2026, 12, 7)
COLLEGE = TimeBlock(MONDAY.replace(hour=9), MONDAY.replace(hour=16))
WEEKDAYS = "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"


def test_weekday_routine_skips_weekend():
    week = expand_occurrences(COLLEGE, WEEKDAYS, MONDAY, datetime(2026, 12, 14))
    assert len(week) == 5
    assert all(block.start.weekday() < 5 for block in week)


def test_one_off_event_only_when_in_range():
    assert expand_occurrences(COLLEGE, None, MONDAY, datetime(2026, 12, 8)) == [COLLEGE]
    assert expand_occurrences(COLLEGE, None, datetime(2026, 12, 8), datetime(2026, 12, 9)) == []


def test_occurrence_already_running_at_range_start_is_included():
    midday = MONDAY.replace(hour=12)
    blocks = expand_occurrences(COLLEGE, WEEKDAYS, midday, midday.replace(hour=13))
    assert blocks == [COLLEGE]


def test_skipped_occurrence_is_left_out():
    tuesday_start = COLLEGE.start.replace(day=8)
    week = expand_occurrences(COLLEGE, WEEKDAYS, MONDAY, datetime(2026, 12, 14), skipped=[tuesday_start])
    assert len(week) == 4
    assert all(block.start != tuesday_start for block in week)


def test_is_occurrence():
    assert is_occurrence(COLLEGE, WEEKDAYS, COLLEGE.start.replace(day=9))  # Wednesday 9:00
    assert not is_occurrence(COLLEGE, WEEKDAYS, COLLEGE.start.replace(day=12))  # Saturday
    assert not is_occurrence(COLLEGE, WEEKDAYS, COLLEGE.start.replace(day=9, hour=10))
    assert is_occurrence(COLLEGE, None, COLLEGE.start)


def test_move_series_changes_time_of_day_and_length_only():
    wednesday = COLLEGE.start.replace(day=9)
    new = TimeBlock(wednesday.replace(hour=10), wednesday.replace(hour=15))  # 10-15 instead of 9-16
    moved = move_series(COLLEGE, wednesday, new)
    assert moved == TimeBlock(MONDAY.replace(hour=10), MONDAY.replace(hour=15))
    week = expand_occurrences(moved, WEEKDAYS, MONDAY, datetime(2026, 12, 14))
    assert len(week) == 5 and all(b.start.hour == 10 and b.minutes == 300 for b in week)


def test_move_series_to_another_day_is_refused():
    wednesday = COLLEGE.start.replace(day=9)
    thursday = TimeBlock(wednesday.replace(day=10), wednesday.replace(day=10, hour=16))
    with pytest.raises(ValueError):
        move_series(COLLEGE, wednesday, thursday)
