"""
weekly_checkin.py — The Sunday check-in: what last week looked like, per area, in counted numbers,
and the opt-in weekly email (off by default).

Called by: services/progress_service.py (the card on Today), services/reminder_service.py (the email)
Calls:     skills/life_areas.py (AreaSession, week_bounds, DEFAULT_NAMES), skills/reminders.py (quiet hours)
Tested in: tests/unit/skills/test_weekly_checkin.py

Which week: on Sunday it is the week ending today (Monday to today); on Monday and Tuesday it is the
week that just ended. The card shows on those three days only. The email goes once a week, on Sunday
from 18:00 local time, never in quiet hours. No model: every number is counted here.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.skills.life_areas import DEFAULT_NAMES, AreaSession, week_bounds
from app.skills.reminders import in_quiet_hours

EMAIL_HOUR = 18  # Sunday evening, local time
SHOW_WEEKDAYS = (6, 0, 1)  # Sunday, Monday, Tuesday (Python: Monday = 0)

FOOTER = (
    "You get this because you turned on the weekly check-in. Turn it off in AIm: You -> Reminders.\n"
    "AI-generated plan · may contain mistakes · you're in control of what you follow."
)


@dataclass(frozen=True)
class AreaLine:
    area: str
    planned_minutes: int
    done_minutes: int


@dataclass(frozen=True)
class WeeklyCheckin:
    week_start: date
    week_end: date
    planned_minutes: int
    done_minutes: int
    sessions_done: int  # done or partly done
    sessions_missed: int
    sessions_total: int
    best_day: date | None  # the day with the most work done
    best_day_minutes: int
    areas: list[AreaLine]
    strongest_area: str | None  # the area with the highest share done (of planned)
    weakest_area: str | None  # the area with the lowest share done, when it is under half


def checkin_week(today: date) -> tuple[date, date]:
    """Sunday: this week (Mon..Sun). Any other day: the week that ended last Sunday."""
    start, end = week_bounds(today)
    if today.weekday() == 6:
        return start, end
    return start - timedelta(days=7), start - timedelta(days=1)


def show_checkin(today: date) -> bool:
    return today.weekday() in SHOW_WEEKDAYS


def summarise(sessions: Iterable[AreaSession], today: date, tz: ZoneInfo) -> WeeklyCheckin | None:
    """The check-in for the week `checkin_week(today)`; None when nothing was booked that week."""
    start, end = checkin_week(today)
    planned: dict[str, int] = {}
    done: dict[str, int] = {}
    by_day: dict[date, int] = {}
    n_done = n_missed = n_total = 0
    for s in sessions:
        day = s.starts_at.astimezone(tz).date()
        if not start <= day <= end:
            continue
        n_total += 1
        planned[s.area] = planned.get(s.area, 0) + s.booked_minutes
        done[s.area] = done.get(s.area, 0) + s.done_minutes
        by_day[day] = by_day.get(day, 0) + s.done_minutes
        n_done += s.status in ("done", "partial")
        n_missed += s.status == "missed"
    if n_total == 0:
        return None
    areas = [AreaLine(a, planned[a], done.get(a, 0)) for a in DEFAULT_NAMES if a in planned]
    shares = [(a.done_minutes / a.planned_minutes, a.area) for a in areas if a.planned_minutes > 0]
    strongest = max(shares)[1] if len(shares) > 1 else None
    low_share, low_area = min(shares) if shares else (1.0, None)
    best_day, best_minutes = max(by_day.items(), key=lambda kv: (kv[1], kv[0])) if by_day else (None, 0)
    return WeeklyCheckin(
        week_start=start,
        week_end=end,
        planned_minutes=sum(planned.values()),
        done_minutes=sum(done.values()),
        sessions_done=n_done,
        sessions_missed=n_missed,
        sessions_total=n_total,
        best_day=best_day if best_minutes > 0 else None,
        best_day_minutes=best_minutes,
        areas=areas,
        strongest_area=strongest,
        weakest_area=low_area if low_share < 0.5 and low_area != strongest else None,
    )


def email_due(now: datetime, sent_on: date | None, quiet_start: time | None, quiet_end: time | None) -> bool:
    """`now` is aware, in the user's time zone. Sunday from 18:00, once per week, not in quiet hours."""
    if now.weekday() != 6 or now.hour < EMAIL_HOUR:
        return False
    if sent_on is not None and sent_on >= week_bounds(now.date())[0]:
        return False
    return not in_quiet_hours(now.timetz().replace(tzinfo=None), quiet_start, quiet_end)


def _hours(minutes: int) -> str:
    h, m = divmod(max(0, minutes), 60)
    if h and m:
        return f"{h} h {m} min"
    return f"{h} h" if h else f"{m} min"


def checkin_email(name: str | None, week: WeeklyCheckin, area_names: dict[str, str]) -> tuple[str, str]:
    """(subject, body): plain text, the same numbers as the card on Today."""
    label = {a: area_names.get(a) or DEFAULT_NAMES[a] for a in DEFAULT_NAMES}
    subject = f"Your week with AIm: {_hours(week.done_minutes)} done of {_hours(week.planned_minutes)}"
    lines = [
        f"Hi{' ' + name if name else ''},",
        "",
        f"Your week, {week.week_start:%a %d %b} to {week.week_end:%a %d %b}:",
        f"- {week.sessions_done} of {week.sessions_total} sessions done, {week.sessions_missed} missed.",
        f"- {_hours(week.done_minutes)} done of {_hours(week.planned_minutes)} planned.",
    ]
    if week.best_day:
        lines.append(f"- Best day: {week.best_day:%A} ({_hours(week.best_day_minutes)}).")
    lines += ["", "By area:"]
    lines += [
        f"- {label[a.area]}: {_hours(a.done_minutes)} of {_hours(a.planned_minutes)}" for a in week.areas
    ]
    if week.weakest_area:
        lines += ["", f"{label[week.weakest_area]} slipped this week. Open AIm to move the missed sessions."]
    lines += ["", FOOTER]
    return subject, "\n".join(lines)
