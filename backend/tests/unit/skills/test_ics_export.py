"""
test_ics_export.py — The .ics export: valid calendar, stable UIDs, times kept exactly, reminders.

Called by: pytest.  Calls: skills/ics_export.py.  Tested in: this file.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from icalendar import Calendar

from app.skills.ics_export import IcsSession, build_ics, filename_for

NOW = datetime(2026, 12, 9, 6, 0, tzinfo=UTC)


def _session(hour: int, title: str = "Read chapter 1") -> IcsSession:
    start = NOW + timedelta(days=1, hours=hour)
    return IcsSession(uuid.uuid5(uuid.NAMESPACE_DNS, f"s{hour}"), title, start, start + timedelta(minutes=45))


def test_events_keep_times_order_and_stable_uids() -> None:
    later, earlier = _session(5), _session(2)
    cal = Calendar.from_ical(build_ics("Crack GATE", [later, earlier], NOW))
    events = cal.walk("VEVENT")
    assert [e.decoded("dtstart") for e in events] == [earlier.starts_at, later.starts_at]
    assert events[0].decoded("dtend") == earlier.ends_at
    assert str(events[0]["uid"]) == f"{earlier.id}@aim"
    assert "Crack GATE" in str(cal["x-wr-calname"])
    assert not cal.walk("VALARM")


def test_reminder_adds_one_display_alarm_per_session() -> None:
    cal = Calendar.from_ical(build_ics("Run 5 km", [_session(1), _session(3)], NOW, reminder_minutes=15))
    alarms = cal.walk("VALARM")
    assert len(alarms) == 2
    assert all(a.decoded("trigger") == timedelta(minutes=-15) for a in alarms)


def test_empty_plan_is_still_a_valid_calendar() -> None:
    cal = Calendar.from_ical(build_ics("Nothing yet", [], NOW))
    assert cal.walk("VEVENT") == []


@pytest.mark.parametrize("bad", [5, -15, 120])
def test_unknown_reminder_is_refused(bad: int) -> None:
    with pytest.raises(ValueError):
        build_ics("x", [], NOW, reminder_minutes=bad)


def test_naive_times_are_refused() -> None:
    with pytest.raises(ValueError):
        build_ics("x", [], datetime(2026, 12, 9))


@given(st.text(max_size=120))
def test_file_name_is_always_safe(title: str) -> None:
    name = filename_for(title)
    assert name.startswith("aim-") and name.endswith(".ics")
    assert all(c.isalnum() or c in "-." for c in name)
