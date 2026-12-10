"""
ics_export.py — Turns a goal's planned sessions into an .ics file (RFC 5545) that any phone or laptop
calendar can import, with an optional reminder before each session.

Called by: services/goal_service.py (GET /goals/{id}/export.ics)
Calls:     icalendar (pure: no I/O, no clock — "now" is passed in)
Tested in: tests/unit/skills/test_ics_export.py

Every time here comes from the database (the booked sessions); nothing is invented. The UID of each
event is stable (session id @ aim), so importing the file again updates events instead of doubling them.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from icalendar import Alarm, Calendar, Event

PRODID = "-//AIm//Goal export//EN"
REMINDER_CHOICES = (0, 10, 15, 30, 60)  # minutes before a session; 0 = no reminder
MAX_SUMMARY = 200


@dataclass(frozen=True)
class IcsSession:
    id: uuid.UUID
    title: str
    starts_at: datetime  # timezone-aware
    ends_at: datetime


def valid_reminder(minutes: int) -> bool:
    return minutes in REMINDER_CHOICES


def build_ics(
    goal_title: str,
    sessions: list[IcsSession],
    now: datetime,
    reminder_minutes: int = 0,
    url: str | None = None,
) -> bytes:
    """The calendar file. Sessions keep their order by start; an empty plan gives an empty calendar."""
    if not valid_reminder(reminder_minutes):
        raise ValueError(f"reminder must be one of {REMINDER_CHOICES}")
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    cal = Calendar()
    cal.add("prodid", PRODID)
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")
    cal.add("x-wr-calname", f"AIm · {goal_title}"[:MAX_SUMMARY])

    for s in sorted(sessions, key=lambda x: x.starts_at):
        if s.starts_at.tzinfo is None or s.ends_at <= s.starts_at:
            raise ValueError(f"session {s.id} has bad times")
        event = Event()
        event.add("uid", f"{s.id}@aim")
        event.add("dtstamp", now)
        event.add("dtstart", s.starts_at)
        event.add("dtend", s.ends_at)
        event.add("summary", s.title[:MAX_SUMMARY])
        event.add("description", f"Part of your goal: {goal_title}")
        if url:
            event.add("url", url)
        if reminder_minutes:
            alarm = Alarm()
            alarm.add("action", "DISPLAY")
            alarm.add("description", f"{s.title[:MAX_SUMMARY]} in {reminder_minutes} min")
            alarm.add("trigger", timedelta(minutes=-reminder_minutes))
            event.add_component(alarm)
        cal.add_component(event)
    return bytes(cal.to_ical())


def filename_for(goal_title: str) -> str:
    """A safe download name: letters, digits and dashes only."""
    slug = "".join(c if c.isalnum() else "-" for c in goal_title.lower()).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return f"aim-{slug[:60] or 'goal'}.ics"
