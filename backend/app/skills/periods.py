"""
periods.py — Turns a period LABEL ("last_week") into exact start and end times in the user's zone.

Called by: services/insights_service.py (the Insights agent picks a label, never dates)
Calls:     nothing (pure Python)
Tested in: tests/unit/skills/test_periods.py

Weeks start on Monday. `end` is exclusive. "all_time" starts at 2000-01-01; "next_7_days" looks
ahead from now (for "what's coming up").
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from enum import StrEnum


class Period(StrEnum):
    TODAY = "today"
    YESTERDAY = "yesterday"
    THIS_WEEK = "this_week"
    LAST_WEEK = "last_week"
    LAST_7_DAYS = "last_7_days"
    THIS_MONTH = "this_month"
    LAST_MONTH = "last_month"
    LAST_30_DAYS = "last_30_days"
    LAST_4_WEEKS = "last_4_weeks"
    NEXT_7_DAYS = "next_7_days"
    ALL_TIME = "all_time"


LABELS = {
    Period.TODAY: "today",
    Period.YESTERDAY: "yesterday",
    Period.THIS_WEEK: "this week",
    Period.LAST_WEEK: "last week",
    Period.LAST_7_DAYS: "the last 7 days",
    Period.THIS_MONTH: "this month",
    Period.LAST_MONTH: "last month",
    Period.LAST_30_DAYS: "the last 30 days",
    Period.LAST_4_WEEKS: "the last 4 weeks",
    Period.NEXT_7_DAYS: "the next 7 days",
    Period.ALL_TIME: "so far",
}


def period_range(period: Period, now: datetime) -> tuple[datetime, datetime]:
    """[start, end) for the period; `now` must carry the user's time zone."""
    tz = now.tzinfo
    midnight = datetime.combine(now.date(), time(0), tzinfo=tz)
    monday = midnight - timedelta(days=now.weekday())
    first = midnight.replace(day=1)
    match period:
        case Period.TODAY:
            return midnight, midnight + timedelta(days=1)
        case Period.YESTERDAY:
            return midnight - timedelta(days=1), midnight
        case Period.THIS_WEEK:
            return monday, monday + timedelta(days=7)
        case Period.LAST_WEEK:
            return monday - timedelta(days=7), monday
        case Period.LAST_7_DAYS:
            return midnight - timedelta(days=6), midnight + timedelta(days=1)
        case Period.THIS_MONTH:
            return first, _next_month(first)
        case Period.LAST_MONTH:
            previous = (first - timedelta(days=1)).replace(day=1)
            return previous, first
        case Period.LAST_30_DAYS:
            return midnight - timedelta(days=29), midnight + timedelta(days=1)
        case Period.LAST_4_WEEKS:  # this week and the 3 before it, Monday to Sunday
            return monday - timedelta(days=21), monday + timedelta(days=7)
        case Period.NEXT_7_DAYS:
            return now, now + timedelta(days=7)
        case Period.ALL_TIME:
            return datetime(2000, 1, 1, tzinfo=tz), now + timedelta(days=3660)
    raise ValueError(period)


def _next_month(first: datetime) -> datetime:
    return (first + timedelta(days=32)).replace(day=1)
