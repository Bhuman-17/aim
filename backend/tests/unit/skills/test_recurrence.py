"""Tests for skills/recurrence.py."""

from datetime import datetime

from app.skills.recurrence import expand_occurrences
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
