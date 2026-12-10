"""
briefing.py — The opt-in daily briefing email: when it is due and what it says.

Called by: services/reminder_service.py
Calls:     skills/reminders.py (quiet hours)
Tested in: tests/unit/skills/test_briefing.py

Plain text, built from the user's own sessions and goal standings (no model). Due once a day, from the
chosen hour (local time) on, never in quiet hours. The footer says how to stop it and carries the
AI-generated line (docs/DISCLAIMERS.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from app.skills.reminders import in_quiet_hours

FOOTER = (
    "You get this because you turned on the daily briefing. Turn it off in AIm: You -> Reminders.\n"
    "AI-generated plan · may contain mistakes · you're in control of what you follow."
)


@dataclass(frozen=True)
class BriefingSession:
    title: str
    starts_at: datetime
    ends_at: datetime


def briefing_due(
    now: datetime, hour: int, sent_on: date | None, quiet_start: time | None, quiet_end: time | None
) -> bool:
    """`now` is aware, in the user's time zone."""
    if sent_on == now.date() or now.hour < hour:
        return False
    return not in_quiet_hours(now.timetz().replace(tzinfo=None), quiet_start, quiet_end)


def briefing_email(
    name: str | None, today: date, sessions: list[BriefingSession], standings: list[str], tz
) -> tuple[str, str]:
    """(subject, body). `standings` are skills/standing.py sentences, one per planned goal."""
    count = len(sessions)
    subject = (
        f"Your day with AIm: {count} session{'s' if count != 1 else ''}" if count else "Your day with AIm"
    )
    lines = [f"Good morning{' ' + name if name else ''},", "", f"Today, {today:%a %d %b}:"]
    if sessions:
        for s in sorted(sessions, key=lambda s: s.starts_at):
            lines.append(f"- {s.starts_at.astimezone(tz):%H:%M}-{s.ends_at.astimezone(tz):%H:%M} {s.title}")
    else:
        lines.append("- Nothing booked today.")
    if standings:
        lines += ["", "Your goals:"] + [f"- {line}" for line in standings]
    lines += ["", FOOTER]
    return subject, "\n".join(lines)
