"""
reminders.py — Which reminders are due now: "15 min before", "deadline in 3 days", "goal at risk".

Called by: services/reminder_service.py (every few minutes, per user)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_reminders.py

Pure rules on facts the service reads from the database; the times and day counts are computed here,
never by a model. Each reminder carries a dedupe key, so the same reminder is never stored twice
(unique per user in the notifications table): a moved session gets a new key and reminds again,
a deadline reminds once, "at risk" at most once per ISO week per goal. Nothing is due during quiet
hours (a window that may cross midnight, e.g. 22:00-07:00).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta

REMINDER_MINUTES = (5, 10, 15, 30, 60)


@dataclass(frozen=True)
class ReminderPrefs:
    reminders_on: bool = True
    reminder_minutes: int = 15
    deadline_days: int = 3
    at_risk_alerts: bool = True
    quiet_start: time | None = None
    quiet_end: time | None = None


@dataclass(frozen=True)
class UpcomingSession:
    session_id: str
    title: str
    starts_at: datetime  # aware


@dataclass(frozen=True)
class GoalFact:
    goal_id: str
    title: str
    deadline: datetime  # aware
    at_risk: bool = False
    fix: str = ""  # skills/standing.py: "To catch up, add ..."


@dataclass(frozen=True)
class Reminder:
    kind: str  # session_soon | deadline_soon | goal_at_risk
    key: str
    title: str
    body: str
    link: str


def in_quiet_hours(now: time, start: time | None, end: time | None) -> bool:
    if start is None or end is None or start == end:
        return False
    if start < end:
        return start <= now < end
    return now >= start or now < end  # crosses midnight


def due_reminders(
    now: datetime, prefs: ReminderPrefs, sessions: list[UpcomingSession], goals: list[GoalFact]
) -> list[Reminder]:
    """`now` is aware and in the user's time zone; session and goal times may be in any zone."""
    if in_quiet_hours(now.timetz().replace(tzinfo=None), prefs.quiet_start, prefs.quiet_end):
        return []
    out: list[Reminder] = []
    if prefs.reminders_on:
        window = timedelta(minutes=prefs.reminder_minutes)
        for s in sorted(sessions, key=lambda s: s.starts_at):
            if now < s.starts_at <= now + window:
                minutes = math.ceil((s.starts_at - now).total_seconds() / 60)
                local = s.starts_at.astimezone(now.tzinfo)
                out.append(
                    Reminder(
                        "session_soon",
                        f"session:{s.session_id}:{s.starts_at.isoformat()}",
                        f"In {minutes} min: {s.title}"[:200],
                        f"Starts at {local:%H:%M}.",
                        "/calendar",
                    )
                )
        for g in goals:
            days = (g.deadline.astimezone(now.tzinfo).date() - now.date()).days
            if g.deadline > now and days <= prefs.deadline_days:
                when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
                out.append(
                    Reminder(
                        "deadline_soon",
                        f"deadline:{g.goal_id}:{g.deadline.date().isoformat()}",
                        f"{g.title} is due {when}"[:200],
                        f"Deadline: {g.deadline.astimezone(now.tzinfo):%a %d %b}.",
                        f"/goals/{g.goal_id}",
                    )
                )
    if prefs.at_risk_alerts:
        year, week, _ = now.isocalendar()
        for g in goals:
            if g.at_risk and g.deadline > now:
                out.append(
                    Reminder(
                        "goal_at_risk",
                        f"at_risk:{g.goal_id}:{year}-W{week:02d}",
                        f"{g.title} is at risk"[:200],
                        (g.fix or "Open the goal to see what to change.")[:1000],
                        f"/goals/{g.goal_id}",
                    )
                )
    return out
