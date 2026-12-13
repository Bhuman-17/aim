"""Tests for services/plan_service.compute_schedule: the preview numbers, without a database."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.services import plan_service
from app.services.plan_service import compute_schedule, options_when_short, plan_window
from app.skills.effort_estimator import SkillLevel
from app.skills.plan_inputs import PlanInputs, Shape
from app.skills.scheduler import FocusLevel
from app.skills.time_block import TimeBlock

TZ = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 7, 8, 0, tzinfo=TZ)  # Monday morning


def evenings(days: int, hours: int = 3) -> list[TimeBlock]:
    out = []
    for d in range(days):
        start = (NOW + timedelta(days=d)).replace(hour=19, minute=0)
        out.append(TimeBlock(start, start + timedelta(hours=hours)))
    return out


def draft(shape: str, minutes=(60, 120), optional=(False, False), leads=("early", "late")):
    return {
        "title": "Goal",
        "domain": "test",
        "plan_shape": shape,
        "summary": "",
        "steps": [
            {"position": i + 1, "title": f"Step {i + 1}", "est_minutes": m, "optional": o, "lead_time": lead}
            for i, (m, o, lead) in enumerate(zip(minutes, optional, leads, strict=True))
        ],
    }


def test_effort_plan_fits_before_the_deadline_day():
    inputs = PlanInputs(Shape.EFFORT, SkillLevel.BEGINNER, deadline=date(2026, 12, 14))
    out = compute_schedule(draft("effort"), inputs, evenings(10), FocusLevel.MEDIUM, 2, NOW, TZ)
    assert out.fits and out.needed_minutes == 180
    assert out.ends_on == datetime(2026, 12, 14, 0, 0, tzinfo=TZ)
    assert all(block.end <= out.ends_on for _, block in out.sessions)
    assert [pos for pos, _ in out.sessions] == [1, 2, 2]


def test_effort_plan_that_does_not_fit_reports_leftover_and_options():
    inputs = PlanInputs(Shape.EFFORT, deadline=date(2026, 12, 8))
    plan = draft("effort", minutes=(600, 60), optional=(False, True))
    out = compute_schedule(plan, inputs, evenings(1), FocusLevel.HIGH, 2, NOW, TZ)
    assert not out.fits and out.leftover_minutes > 0
    assert options_when_short(plan, out) == ["more_time", "later_date", "drop_optional"]


def test_countdown_books_each_task_before_its_latest_by_date():
    inputs = PlanInputs(Shape.COUNTDOWN, fixed_date=date(2027, 3, 7))
    out = compute_schedule(draft("countdown"), inputs, evenings(90), FocusLevel.MEDIUM, 2, NOW, TZ)
    assert out.fits
    assert out.latest_by[1] < out.latest_by[2] < out.ends_on
    for pos, block in out.sessions:
        assert block.end <= out.latest_by[pos]


def test_routine_spreads_sessions_and_maps_weeks_to_phases():
    inputs = PlanInputs(Shape.ROUTINE, SkillLevel.BEGINNER, sessions_per_week=3, weeks=4)
    out = compute_schedule(draft("routine"), inputs, evenings(28), FocusLevel.LOW, 2, NOW, TZ)
    assert out.fits and len(out.sessions) == 12
    first_half = [pos for pos, block in out.sessions if block.start < NOW + timedelta(days=14)]
    assert set(first_half) == {1}  # weeks 1-2 -> phase 1, weeks 3-4 -> phase 2
    assert plan_window(inputs, NOW, TZ) == NOW + timedelta(days=28)


def test_nothing_is_booked_before_start_after():
    # G021: an injury -> a week of rest first
    plan = {**draft("routine"), "start_after": "2026-12-14"}
    inputs = PlanInputs(Shape.ROUTINE, SkillLevel.BEGINNER, sessions_per_week=3, weeks=4)
    out = compute_schedule(plan, inputs, evenings(28), FocusLevel.LOW, 2, NOW, TZ)
    assert out.sessions and all(block.start.date() >= date(2026, 12, 14) for _, block in out.sessions)


def whole_days(days: int) -> list[TimeBlock]:
    out = []
    for d in range(1, days + 1):
        start = (NOW + timedelta(days=d)).replace(hour=5, minute=0)
        out.append(TimeBlock(start, start.replace(hour=23)))
    return out


def test_a_stated_time_and_start_day_reach_the_schedule():
    # G060: "kal se gym, subah 6 baje, hafte me 3 din" was booked at 10:00 and 18:00 from today
    plan = {
        **draft("routine"),
        "time_window": {"start": "06:00", "end": "08:00", "exact": True},
        "start_on": "2026-12-08",
    }
    inputs = PlanInputs(Shape.ROUTINE, SkillLevel.BEGINNER, sessions_per_week=3, weeks=4)
    out = compute_schedule(plan, inputs, whole_days(35), FocusLevel.LOW, 2, NOW, TZ)
    assert out.sessions
    assert all(block.start.time() == time(6, 0) for _, block in out.sessions)
    assert all(block.start.date() >= date(2026, 12, 8) for _, block in out.sessions)


def test_a_part_of_day_window_falls_back_when_nothing_fits():
    plan = {**draft("effort"), "time_window": {"start": "05:00", "end": "12:00", "exact": False}}
    inputs = PlanInputs(Shape.EFFORT, SkillLevel.INTERMEDIATE, deadline=date(2026, 12, 20))
    out = compute_schedule(plan, inputs, evenings(10), FocusLevel.MEDIUM, 2, NOW, TZ)
    assert out.sessions  # evenings only: the plan still gets made


def test_a_rest_week_moves_the_routine_instead_of_losing_week_one():
    # E14 bug 4: with a rest week, week 1's sessions had no room and the plan "didn't fit".
    plan = {**draft("routine"), "start_after": "2026-12-14"}
    inputs = PlanInputs(Shape.ROUTINE, SkillLevel.BEGINNER, sessions_per_week=3, weeks=4)
    out = compute_schedule(plan, inputs, evenings(35), FocusLevel.LOW, 2, NOW, TZ)
    assert out.leftover_minutes == 0 and len(out.sessions) == 12
    assert out.ends_on == datetime(2026, 12, 14, tzinfo=TZ) + timedelta(days=28)


def test_before_clearance_only_the_checkup_is_booked_never_training():
    """G021 / user test T5: with a current injury nothing but the doctor/physio visit is placed."""
    from app.skills.care_rules import with_clearance_step

    plan = {**draft("routine"), "waits_for_clearance": True}
    plan["steps"] = with_clearance_step(plan["steps"])
    inputs = PlanInputs(Shape.ROUTINE, SkillLevel.BEGINNER, sessions_per_week=3, weeks=4)
    out = compute_schedule(plan, inputs, evenings(28), FocusLevel.LOW, 2, NOW, TZ)
    assert out.sessions and {pos for pos, _ in out.sessions} == {1}
    assert all(block.start < NOW + timedelta(days=14) for _, block in out.sessions)


def test_one_hour_a_day_gives_one_hour_session_a_day():
    # G063: "1 hour a day" was booked as several sessions a day
    plan = {**draft("effort", minutes=(300, 300)), "session_minutes": 60}
    inputs = PlanInputs(Shape.EFFORT, SkillLevel.INTERMEDIATE, deadline=date(2026, 12, 31))
    out = compute_schedule(plan, inputs, whole_days(20), FocusLevel.MEDIUM, 3, NOW, TZ)
    days = [block.start.date() for _, block in out.sessions]
    assert len(days) == len(set(days))  # one a day
    assert all(block.minutes == 60 for _, block in out.sessions)


def test_a_deadline_today_runs_to_midnight_and_tonight_is_planned():
    # "by tonight": the plan ends at the end of today, not at its start (golden G056)
    inputs = PlanInputs(Shape.EFFORT, SkillLevel.BEGINNER, deadline=NOW.date())
    assert plan_window(inputs, NOW, TZ) == datetime.combine(NOW.date() + timedelta(days=1), time(0, 0), TZ)
    later = PlanInputs(Shape.EFFORT, SkillLevel.BEGINNER, deadline=date(2026, 12, 20))
    assert plan_window(later, NOW, TZ) == datetime(
        2026, 12, 20, 0, 0, tzinfo=TZ
    )  # the exam day itself is free


def test_trip_days_go_on_the_trip_dates_and_only_prep_work_becomes_sessions():
    # golden G001/G008: "Day 1: ..." on the first trip day, never as a session today (day run item 6)
    plan = draft(
        "itinerary", minutes=(60, 120, 120), optional=(False, False, False), leads=("early", "late", "late")
    )
    plan["steps"][1]["title"] = "Day 1: arrive and rest"
    plan["steps"][2]["title"] = "Day 2: old town walk"
    start = NOW.date() + timedelta(days=20)
    inputs = PlanInputs(Shape.COUNTDOWN, SkillLevel.BEGINNER, fixed_date=start)
    out = compute_schedule(plan, inputs, evenings(20), FocusLevel.MEDIUM, 2, NOW, TZ, trip_end=None)
    assert out.trip_days == {2: start, 3: start + timedelta(days=1)}
    assert {pos for pos, _ in out.sessions} == {1}  # only the prep step (the visa/booking) is a session
    assert out.fits and out.needed_minutes == 60


def test_a_routine_steps_hours_are_its_booked_sessions():
    """Production, 12 Dec 2026: the plan page said 12 h while 5 h 45 min were booked."""
    plan = draft("routine")
    inputs = PlanInputs(Shape.ROUTINE, level=SkillLevel.BEGINNER, sessions_per_week=3, weeks=4)
    out = compute_schedule(plan, inputs, evenings(28), FocusLevel.LOW, 2, NOW, TZ)
    minutes = plan_service.step_minutes(plan, out)
    assert sum(minutes.values()) == sum(block.minutes for _, block in out.sessions) == out.needed_minutes
    effort = draft("effort")
    assert plan_service.step_minutes(effort, out) == {
        s["position"]: s["est_minutes"] for s in effort["steps"]
    }


def test_more_steps_than_weeks_still_gives_every_step_a_session():
    assert plan_service.routine_phases([1, 1, 1, 2, 2, 2], 6, 2) == [0, 1, 2, 3, 4, 5]
    assert plan_service.routine_phases([1, 2, 3, 4], 2, 4) == [0, 0, 1, 1]


@pytest.mark.parametrize("shape", ["itinerary", "countdown"])
def test_a_three_day_trip_is_three_days_in_a_row_and_due_on_its_last_day(shape):
    """Production, 12 Dec 2026: a 3-day trip showed Dec 16, 19 and 22, and a due date that wasn't its end."""
    plan = draft(shape, minutes=(60, 120, 120, 120), optional=(False,) * 4, leads=("early",) + ("late",) * 3)
    plan["area"] = "travel"
    for n in (1, 2, 3):
        plan["steps"][n]["title"] = f"Day {n}: sight {n}"
    start = NOW.date() + timedelta(days=15)
    inputs = PlanInputs(Shape.COUNTDOWN, SkillLevel.BEGINNER, fixed_date=start)
    for stated_end, last in ((None, 2), (start + timedelta(days=3), 3), (start - timedelta(days=9), 2)):
        out = compute_schedule(plan, inputs, evenings(15), FocusLevel.MEDIUM, 2, NOW, TZ, stated_end)
        assert list(out.trip_days.values()) == [start + timedelta(days=n) for n in range(3)]
        assert out.due is not None and out.due.date() == start + timedelta(days=last)
        assert out.sessions and {pos for pos, _ in out.sessions} == {1}
        assert all(block.end.date() < start for _, block in out.sessions)


def test_the_free_time_shown_and_does_it_fit_use_one_number():
    """Work left over by the daily limits: "you have" is what can really be booked."""
    short = plan_service.ScheduleOutcome(
        sessions=[], needed_minutes=240, available_minutes=3060, leftover_minutes=60, ends_on=NOW
    )
    assert not short.fits and short.available_minutes == 180
    fits = plan_service.ScheduleOutcome(
        sessions=[], needed_minutes=240, available_minutes=3060, leftover_minutes=0, ends_on=NOW
    )
    assert fits.fits and fits.available_minutes == 3060


def test_a_hotel_errand_of_15_minutes_is_booked_and_the_stay_is_not_work():
    """Production, 12 Dec 2026: a hotel stay counted its days as hours and did not fit in 51 free hours."""
    plan = draft("countdown", minutes=(15, 180), leads=("early", "late"))
    plan["area"] = "travel"
    plan["steps"][0]["title"], plan["steps"][1]["title"] = "Book the hotel", "Day 1: Check in"
    inputs = PlanInputs(shape=Shape.COUNTDOWN, fixed_date=date(2026, 12, 14))
    out = compute_schedule(plan, inputs, evenings(7), FocusLevel.MEDIUM, 3, NOW, TZ)
    assert (out.needed_minutes, out.leftover_minutes, out.fits) == (15, 0, True)
    assert list(out.trip_days.values()) == [date(2026, 12, 14)]
