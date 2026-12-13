"""skills/progress.py: done minutes, pace, burndown vs ideal, planned vs actual per week, step progress."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from hypothesis import given
from hypothesis import strategies as st

from app.skills.progress import (
    MAX_POINTS,
    MAX_WEEKS,
    Pace,
    SessionFact,
    StepFact,
    burndown,
    planned_vs_actual,
    step_progress,
    summarise,
    trip_forecast,
    week_start,
    work_steps,
)

IST = ZoneInfo("Asia/Kolkata")
STEPS = [StepFact(1, "Syllabus", 120), StepFact(2, "Past papers", 240)]


def at(day: int, hour: int = 10) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=IST)


def session(day, status="planned", minutes=60, actual=None, position=1, hour=10):
    start = at(day, hour)
    return SessionFact(position, start, start + timedelta(minutes=minutes), status, actual)


def test_done_minutes_by_status():
    assert session(1, "done").done_minutes == 60
    assert session(1, "done", actual=45).done_minutes == 45
    assert session(1, "partial", actual=20).done_minutes == 20
    assert session(1, "partial").done_minutes == 0
    assert session(1, "missed").done_minutes == 0
    assert session(1, "planned").done_minutes == 0


def test_summary_counts_and_pace():
    sessions = [
        session(1, "done"),
        session(2, "partial", actual=30),
        session(3, "missed"),
        session(9),
        session(8),
    ]
    out = summarise(STEPS, sessions, now=at(5))
    assert (out.total_minutes, out.done_minutes, out.left_minutes) == (360, 90, 270)
    assert out.percent == 25
    assert out.due_minutes == 120  # day 1 + day 2; the missed one is booked again later
    assert out.pace == Pace.ON_TRACK  # 90 done is within the 30-minute slack of 120 due
    assert (out.sessions_done, out.sessions_missed, out.sessions_left) == (2, 1, 2)
    assert out.next_session == at(8)


def test_pace_labels():
    assert summarise(STEPS, [session(9)], now=at(1)).pace == Pace.NOT_STARTED
    assert summarise(STEPS, [session(1, "done")], now=at(5)).pace == Pace.ON_TRACK
    assert summarise(STEPS, [session(1, "done", minutes=60, actual=200)], now=at(5)).pace == Pace.AHEAD
    assert summarise(STEPS, [session(1), session(2)], now=at(5)).pace == Pace.BEHIND
    assert summarise(STEPS, [session(1, "done", minutes=360)], now=at(5)).pace == Pace.DONE


def test_burndown_ideal_falls_to_zero_and_actual_stops_today():
    sessions = [session(2, "done", minutes=120), session(4, "done", minutes=60), session(9)]
    points = burndown(360, date(2026, 12, 1), date(2026, 12, 10), sessions, date(2026, 12, 5), IST)
    assert points[0].ideal == 360 and points[-1].ideal == 0
    by_day = {p.day.day: p for p in points}
    assert by_day[1].actual == 360 and by_day[2].actual == 240 and by_day[5].actual == 180
    assert by_day[6].actual is None and by_day[10].actual is None


def test_burndown_uses_the_users_day_not_utc():
    late = SessionFact(
        1, datetime(2026, 12, 1, 18, 0, tzinfo=UTC), datetime(2026, 12, 1, 19, 0, tzinfo=UTC), "done"
    )
    points = burndown(120, date(2026, 12, 1), date(2026, 12, 3), [late], date(2026, 12, 3), IST)
    assert [p.actual for p in points] == [120, 60, 60]  # 00:30 IST on 2 Dec


def test_long_plans_are_sampled():
    points = burndown(6000, date(2026, 1, 1), date(2026, 12, 31), [], date(2026, 6, 15), IST)
    assert len(points) <= MAX_POINTS + 2
    assert points[-1].day == date(2026, 12, 31) and date(2026, 6, 15) in [p.day for p in points]


def test_planned_vs_actual_per_week_until_this_week():
    sessions = [session(1, "done"), session(2, "missed"), session(8, "partial", actual=30), session(20)]
    weeks = planned_vs_actual(sessions, date(2026, 12, 9), IST)
    assert [(w.week_start, w.planned, w.actual) for w in weeks] == [
        (date(2026, 11, 30), 120, 60),
        (date(2026, 12, 7), 60, 30),
    ]
    assert planned_vs_actual([], date(2026, 12, 9), IST) == []


def test_step_progress_caps_at_100():
    bars = step_progress(
        STEPS, [session(1, "done", minutes=200), session(2, "partial", actual=60, position=2)]
    )
    assert [(b.position, b.done_minutes, b.percent) for b in bars] == [(1, 200, 100), (2, 60, 25)]


facts = st.builds(
    lambda day, hour, minutes, status, actual, pos: session(day, status, minutes, actual, pos, hour),
    st.integers(1, 28),
    st.integers(6, 20),
    st.integers(15, 180),
    st.sampled_from(["planned", "done", "partial", "missed"]),
    st.none() | st.integers(0, 300),
    st.integers(1, 2),
)


@given(st.lists(facts, max_size=40), st.integers(1, 28))
def test_properties(sessions, today_day):
    today = date(2026, 12, today_day)
    out = summarise(STEPS, sessions, now=at(today_day, 23))
    assert 0 <= out.percent <= 100 and out.done_minutes >= 0
    assert out.left_minutes == max(0, out.total_minutes - out.done_minutes)
    points = burndown(out.total_minutes, date(2026, 12, 1), date(2026, 12, 28), sessions, today, IST)
    ideals = [p.ideal for p in points]
    assert ideals == sorted(ideals, reverse=True)  # the ideal never goes up
    actuals = [p.actual for p in points if p.actual is not None]
    assert actuals == sorted(actuals, reverse=True)  # remaining work never grows
    assert all(p.actual is None for p in points if p.day > today)
    weeks = planned_vs_actual(sessions, today, IST)
    assert len(weeks) <= MAX_WEEKS
    assert all(w.week_start <= week_start(today) for w in weeks)
    assert sum(b.done_minutes for b in step_progress(STEPS, sessions)) == out.done_minutes


def test_trip_days_are_events_not_hours_of_work():
    steps = [StepFact(1, "Book the hotel", 30), StepFact(2, "Day 1: Arrive", 180), StepFact(3, "Day 2", 180)]
    assert [s.position for s in work_steps(steps, [], is_trip=True)] == [1]
    assert len(work_steps(steps, [], is_trip=False)) == 3
    assert len(work_steps(steps, [session(5, position=2)], is_trip=True)) == 2  # an older plan booked it


def test_a_trip_forecast_never_goes_past_the_trip():
    last, now = at(20).date(), at(10)
    booked = [session(12, minutes=60)]
    assert trip_forecast(60, date(2027, 3, 1), booked, last, now) == (
        at(12).date(),
        False,
    )  # booked: done then
    assert trip_forecast(600, date(2027, 3, 1), booked, last, now) == (None, True)  # can't be done in time
    assert trip_forecast(60, None, [], last, now) == (None, True)  # work left and nothing booked
    assert trip_forecast(0, None, [], last, now) == (None, False)
