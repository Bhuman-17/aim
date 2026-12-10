"""
test_reminders.py — skills/reminders.py: which reminders are due, their keys, quiet hours.
"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from hypothesis import given
from hypothesis import strategies as st

from app.skills.reminders import GoalFact, ReminderPrefs, UpcomingSession, due_reminders, in_quiet_hours

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 10, 18, 0, tzinfo=IST)  # Thursday


def session(minutes_from_now: float, sid: str = "s1") -> UpcomingSession:
    return UpcomingSession(sid, "Couch-to-5K run", NOW + timedelta(minutes=minutes_from_now))


def goal(days: float, at_risk: bool = False) -> GoalFact:
    return GoalFact(
        "g1", "GATE mock tests", NOW + timedelta(days=days), at_risk, "To catch up, add 2 extra sessions."
    )


def test_session_in_the_next_15_minutes_is_reminded_with_its_local_time():
    (r,) = due_reminders(NOW, ReminderPrefs(), [session(12), session(20, "s2"), session(-5, "s3")], [])
    assert r.kind == "session_soon" and r.title == "In 12 min: Couch-to-5K run"
    assert r.body == "Starts at 18:12." and r.link == "/calendar"
    assert r.key.startswith("session:s1:")


def test_a_moved_session_gets_a_new_key():
    first = due_reminders(NOW, ReminderPrefs(), [session(10)], [])[0].key
    moved = due_reminders(NOW, ReminderPrefs(), [session(14)], [])[0].key
    assert first != moved


def test_reminder_minutes_widen_the_window():
    assert due_reminders(NOW, ReminderPrefs(reminder_minutes=30), [session(25)], [])
    assert not due_reminders(NOW, ReminderPrefs(reminder_minutes=5), [session(6)], [])


def test_deadline_within_the_chosen_days_says_when():
    titles = [r.title for r in due_reminders(NOW, ReminderPrefs(), [], [goal(2)])]
    assert titles == ["GATE mock tests is due in 2 days"]
    assert due_reminders(NOW, ReminderPrefs(), [], [goal(0.2)])[0].title == "GATE mock tests is due today"
    assert due_reminders(NOW, ReminderPrefs(), [], [goal(1)])[0].title == "GATE mock tests is due tomorrow"
    assert not due_reminders(NOW, ReminderPrefs(), [], [goal(5)])
    assert not due_reminders(NOW, ReminderPrefs(), [], [goal(-1)])  # past deadlines: nothing


def test_deadline_key_is_stable_across_runs():
    a = due_reminders(NOW, ReminderPrefs(), [], [goal(2)])[0].key
    b = due_reminders(NOW + timedelta(hours=5), ReminderPrefs(), [], [goal(2)])[0].key
    assert a == b == "deadline:g1:2026-12-12"


def test_at_risk_once_a_week_with_the_fix():
    (r,) = due_reminders(NOW, ReminderPrefs(), [], [goal(30, at_risk=True)])
    assert r.kind == "goal_at_risk" and r.title == "GATE mock tests is at risk"
    assert r.body == "To catch up, add 2 extra sessions." and r.key == "at_risk:g1:2026-W50"
    assert r.link == "/goals/g1"
    assert due_reminders(NOW + timedelta(days=7), ReminderPrefs(), [], [goal(30, True)])[0].key != r.key


def test_switches_turn_each_kind_off():
    facts = ([session(10)], [goal(2, at_risk=True)])
    assert {r.kind for r in due_reminders(NOW, ReminderPrefs(reminders_on=False), *facts)} == {"goal_at_risk"}
    kinds = {r.kind for r in due_reminders(NOW, ReminderPrefs(at_risk_alerts=False), *facts)}
    assert kinds == {"session_soon", "deadline_soon"}


def test_nothing_in_quiet_hours_even_across_midnight():
    prefs = ReminderPrefs(quiet_start=time(17, 30), quiet_end=time(7, 0))
    assert due_reminders(NOW, prefs, [session(10)], [goal(2, True)]) == []
    assert due_reminders(NOW.replace(hour=7, minute=0), prefs, [], [goal(2)])  # 07:00: quiet hours are over


def test_quiet_hours_window():
    assert in_quiet_hours(time(23, 0), time(22, 0), time(7, 0))
    assert in_quiet_hours(time(6, 59), time(22, 0), time(7, 0))
    assert not in_quiet_hours(time(7, 0), time(22, 0), time(7, 0))
    assert in_quiet_hours(time(13, 0), time(13, 0), time(14, 0))
    assert not in_quiet_hours(time(13, 0), None, None)
    assert not in_quiet_hours(time(13, 0), time(9, 0), time(9, 0))  # empty window


@given(st.integers(0, 24 * 60 - 1), st.integers(0, 24 * 60 - 1), st.integers(0, 24 * 60 - 1))
def test_quiet_hours_split_the_day_exactly(now_m, start_m, end_m):
    def t(m: int) -> time:
        return time(m // 60, m % 60)

    if start_m == end_m:
        assert not in_quiet_hours(t(now_m), t(start_m), t(end_m))
    else:  # the window and its complement never overlap and cover the day
        assert in_quiet_hours(t(now_m), t(start_m), t(end_m)) != in_quiet_hours(
            t(now_m), t(end_m), t(start_m)
        )
