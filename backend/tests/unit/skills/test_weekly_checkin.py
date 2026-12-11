"""test_weekly_checkin.py — Which week, the counted summary, when the email is due and what it says."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.skills.life_areas import AreaSession
from app.skills.weekly_checkin import checkin_email, checkin_week, email_due, show_checkin, summarise

TZ = ZoneInfo("Asia/Kolkata")
SUNDAY = date(2026, 12, 13)


def s(area, day, minutes, done=0, status="planned"):
    start = datetime(2026, 12, 7, 19, tzinfo=TZ) + timedelta(days=day)  # day 0 = Monday 7 Dec
    return AreaSession(area, start, minutes, done, status)


def test_which_week_and_when_the_card_shows():
    assert checkin_week(SUNDAY) == (date(2026, 12, 7), SUNDAY)
    assert checkin_week(date(2026, 12, 14)) == (date(2026, 12, 7), SUNDAY)  # Monday: the week just ended
    assert [show_checkin(SUNDAY + timedelta(days=d)) for d in range(4)] == [True, True, True, False]


def test_summary_counts_the_week_per_area():
    sessions = [
        s("office", 0, 120, 120, "done"),
        s("office", 1, 120, 120, "done"),
        s("office", 2, 120, 60, "partial"),
    ]
    sessions += [
        s("fitness", 0, 30, 0, "missed"),
        s("fitness", 3, 30, 0, "missed"),
        s("fitness", 5, 30, 30, "done"),
    ]
    sessions += [s("office", 8, 60)]  # next week: not counted
    week = summarise(sessions, SUNDAY, TZ)
    assert week is not None
    assert (week.planned_minutes, week.done_minutes) == (450, 330)
    assert (week.sessions_done, week.sessions_missed, week.sessions_total) == (4, 2, 6)
    assert (
        week.best_day == date(2026, 12, 8) and week.best_day_minutes == 120
    )  # the later of two 120-minute days
    assert [a.area for a in week.areas] == ["office", "fitness"]
    assert (week.strongest_area, week.weakest_area) == ("office", "fitness")
    assert summarise([], SUNDAY, TZ) is None


def test_email_once_a_week_on_sunday_evening_outside_quiet_hours():
    evening = datetime(2026, 12, 13, 18, 30, tzinfo=TZ)
    assert email_due(evening, None, None, None)
    assert not email_due(evening.replace(hour=17), None, None, None)
    assert not email_due(evening - timedelta(days=1), None, None, None)  # Saturday
    assert not email_due(evening, date(2026, 12, 13), None, None)  # already sent this week
    assert email_due(evening, date(2026, 12, 6), None, None)  # sent last week
    assert not email_due(evening, None, time(18), time(7))  # quiet hours


def test_email_text_uses_the_users_area_names():
    week = summarise([s("office", 0, 60, 60, "done"), s("fitness", 1, 60, 0, "missed")], SUNDAY, TZ)
    assert week is not None
    subject, body = checkin_email("Asha", week, {"office": "Day job"})
    assert subject == "Your week with AIm: 1 h done of 2 h"
    assert "- Day job: 1 h of 1 h" in body and "Fitness slipped this week." in body
    assert "1 of 2 sessions done, 1 missed." in body and body.endswith(
        "you're in control of what you follow."
    )
