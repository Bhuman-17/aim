"""
test_briefing.py — skills/briefing.py: when the daily briefing is due and what it says.
"""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from app.skills.briefing import FOOTER, BriefingSession, briefing_due, briefing_email

IST = ZoneInfo("Asia/Kolkata")
MORNING = datetime(2026, 12, 10, 7, 5, tzinfo=IST)


def test_due_once_a_day_from_the_chosen_hour():
    assert briefing_due(MORNING, 7, None, None, None)
    assert briefing_due(MORNING, 7, date(2026, 12, 9), None, None)
    assert not briefing_due(MORNING, 7, date(2026, 12, 10), None, None)  # already sent today
    assert not briefing_due(MORNING, 8, None, None, None)  # too early
    assert not briefing_due(MORNING, 7, None, time(22, 0), time(7, 30))  # quiet hours


def test_email_lists_todays_sessions_and_standings_with_the_footer():
    sessions = [
        BriefingSession(
            "Mock test", datetime(2026, 12, 10, 18, 0, tzinfo=IST), datetime(2026, 12, 10, 19, 30, tzinfo=IST)
        ),
        BriefingSession(
            "Run",
            datetime(2026, 12, 10, 1, 0, tzinfo=ZoneInfo("UTC")),
            datetime(2026, 12, 10, 1, 30, tzinfo=ZoneInfo("UTC")),
        ),
    ]
    subject, body = briefing_email("Asha", date(2026, 12, 10), sessions, ["GATE: on track."], IST)
    assert subject == "Your day with AIm: 2 sessions"
    assert body.splitlines()[:5] == [
        "Good morning Asha,",
        "",
        "Today, Thu 10 Dec:",
        "- 06:30-07:00 Run",
        "- 18:00-19:30 Mock test",
    ]
    assert "- GATE: on track." in body and body.endswith(FOOTER)


def test_empty_day():
    subject, body = briefing_email(None, date(2026, 12, 10), [], [], IST)
    assert subject == "Your day with AIm"
    assert body.startswith("Good morning,\n") and "- Nothing booked today." in body
    assert "Your goals:" not in body
