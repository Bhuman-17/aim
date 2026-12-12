"""
test_time_preference.py — Stated times reach the scheduler: "6 am", "subah 6 baje", "mornings",
"from tomorrow" / "kal se" (golden G060, G063; user test 12 Dec).

Called by: pytest.  Calls: app/skills/time_preference.py.
"""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.skills.time_block import TimeBlock
from app.skills.time_preference import TimeWindow, apply_window, parse_window, start_from, window_from

IST = ZoneInfo("Asia/Kolkata")


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


@pytest.mark.parametrize(
    ("text", "start", "exact"),
    [
        ("6 am", time(6), True),
        ("subah 6 baje", time(6), True),
        ("shaam 6 baje", time(18), True),
        ("7:30 pm", time(19, 30), True),
        ("06:15", time(6, 15), True),
        ("I prefer mornings", time(5), False),
        ("evenings after work", time(17), False),
        ("early morning before office", time(5), False),
    ],
)
def test_parse_window(text, start, exact):
    window = parse_window(text)
    assert window is not None and window.start == start and window.exact is exact


@pytest.mark.parametrize("text", ["I am free", "3 days a week", "running late", "1 hour a day", "25:00"])
def test_no_window_from_ordinary_words(text):
    assert parse_window(text) is None


def test_the_chat_beats_memory_and_memory_is_the_fallback():
    assert window_from({"time_of_day": "subah 6 baje"}, {"preferred_time": "evenings"}).start == time(6)
    assert window_from({}, {"preferred_time": "Prefers mornings"}).start == time(5)
    assert window_from({}, {"home_city": "Pune"}) is None


def test_start_from_tomorrow_and_a_stated_date():
    today = date(2026, 12, 9)
    assert start_from({}, ["kal se gym start karna hai"], today) == date(2026, 12, 10)
    assert start_from({"start_date": "2026-12-14"}, [], today) == date(2026, 12, 14)
    assert start_from({"start_date": "2026-12-01"}, [], today) is None  # past: ignored
    assert start_from({}, ["plan my study"], today) is None


def test_exact_time_keeps_only_days_free_at_that_time():
    slots = [
        TimeBlock(at(10, 5), at(10, 9)),
        TimeBlock(at(11, 7), at(11, 12)),
        TimeBlock(at(12, 18), at(12, 22)),
    ]
    window = TimeWindow(time(6), time(8), exact=True)
    kept = apply_window(slots, window, 30)
    assert kept == [TimeBlock(at(10, 6), at(10, 8))]  # 11 Dec is busy at 6, 12 Dec is evening only


def test_part_of_day_trims_long_free_blocks():
    slots = [TimeBlock(at(10, 6), at(10, 23))]
    kept = apply_window(slots, TimeWindow(time(5), time(12)), 30)
    assert kept == [TimeBlock(at(10, 6), at(10, 12))]


def test_nothing_fits_gives_an_empty_list():
    assert apply_window([TimeBlock(at(10, 18), at(10, 22))], TimeWindow(time(5), time(12)), 30) == []


@pytest.mark.parametrize(
    ("facts", "minutes"),
    [
        ({"daily_time": "1 hour a day"}, 60),
        ({"daily_time": "45 min"}, 45),
        ({"session_length": "1.5 hours"}, 90),
        ({"duration": "2 ghante"}, 120),
        ({"daily_time": "5 hours"}, 180),
        ({"time_of_day": "6 am"}, None),
        ({}, None),
    ],
)
def test_session_minutes(facts, minutes):
    from app.skills.time_preference import session_minutes

    assert session_minutes(facts) == minutes


def test_session_minutes_from_the_users_words():
    from app.skills.time_preference import session_minutes

    words = ["Plan my AWS Solutions Architect study for the next 6 weeks, 1 hour a day."]
    assert session_minutes({"hours_per_weekday": "1"}, words) == 60
    assert session_minutes({}, ["roz 45 min yoga"]) == 45  # "roz" (daily) first is still 45 min a sitting
    assert session_minutes({}, ["45 min daily"]) == 45
    assert session_minutes({}, ["I run 5 km three times a week"]) is None


def test_a_session_length_under_any_session_key_or_in_plain_words_is_kept():
    from app.skills.time_preference import session_minutes

    # G019 / G020: the clarifier's key names vary; the user's own words say it plainly
    assert session_minutes({"hours_per_session": "45 minutes"}) == 45
    assert session_minutes({"duration_per_session": "20 minutes"}) == 20
    assert session_minutes({}, ["Start gym 3 times a week, beginner, I have 45 minutes after work."]) == 45
    assert session_minutes({}, ["20 minutes of yoga every day, habit for 30 days"]) == 20


def test_an_overall_duration_or_a_weekday_budget_is_not_a_session_length():
    from app.skills.time_preference import session_minutes

    assert session_minutes({"duration": "30 days"}) is None
    assert session_minutes({"hours_per_weekday": "3"}) is None  # no unit: not a length
    assert session_minutes({}, ["I can study 3 hours on weekdays and 6 on weekends."]) is None
    assert session_minutes({}, ["Run 5 km in 8 weeks"]) is None
    assert session_minutes({}, ["My exam is in 120 minutes of travel"]) is None  # over 90 min in words


def test_daily_minutes_from_the_users_words_and_facts():
    from app.skills.time_preference import daily_minutes

    weekdays, weekend = range(5), (5, 6)
    caps = daily_minutes(
        {}, ["Clear GATE CSE on 1 Feb 2027. I can study 3 hours on weekdays and 6 on weekends."]
    )
    assert caps == {**{d: 180 for d in weekdays}, **{d: 360 for d in weekend}}
    caps = daily_minutes({}, ["UPSC prelims May 2027, I work 9 to 6 so only 2 hours a day plus Sundays."])
    assert caps == {d: 120 for d in range(6)}  # Sunday is the extra day: no cap
    assert daily_minutes({"hours_per_weekday": "2", "hours_per_weekend_day": "5"}, []) == {
        **{d: 120 for d in weekdays},
        **{d: 300 for d in weekend},
    }
    assert daily_minutes({}, ["Run 5 km in 8 weeks"]) is None
    assert daily_minutes({"duration": "30 days"}, ["20 minutes of yoga every day"]) == {
        d: 20 for d in range(7)
    }


def test_a_time_the_extractor_dropped_is_read_from_the_users_own_words():
    """User test conversation 12 (G060, run 2): 'subah 6 baje' was not extracted, sessions went to 07:00."""
    said = ["kal se gym start karna hai, subah 6 baje, hafte me 3 din"]
    assert window_from({"sessions_per_week": "3"}, {}, said).start == time(6)
    assert window_from({"time_of_day": "evenings"}, {}, said).start == time(17)  # an extracted fact wins
    assert window_from({}, {"preferred_time": "evenings"}, said).start == time(6)  # said now beats memory
    # a deadline's or an event's time is never the session time
    assert window_from({}, {}, ["GATE exam on 7 Feb at 9:30 am, help me plan"]) is None
    assert window_from({}, {}, ["my flight is at 6 am on the 20th"]) is None


@pytest.mark.parametrize(
    "said",
    [
        "I want to run, I wake up at 7 am",
        "my gym closes at 9 pm, plan workouts",
        "I sleep at 11 pm and want to learn guitar",
        "I have college from 9 am to 4 pm, plan my gym",
        "college hai, subah 9 baje, gym plan karo",
        "kids go to school at 8 am, i want yoga",
        "good morning, plan my guitar practice",
    ],
)
def test_a_time_about_something_else_is_never_the_session_time(said):
    assert window_from({}, {}, [said]) is None


@pytest.mark.parametrize("said", ["gym 3 days a week, at 6 am", "start yoga, 6:00 am daily please"])
def test_a_clause_that_is_only_a_time_is_the_session_time(said):
    assert window_from({}, {}, [said]).start == time(6)


@pytest.mark.parametrize(
    ("facts", "said", "expected"),
    [
        ({}, "Ship my side project by 31 Dec. About 15 hours a week.", 900),
        ({"hours_per_week": "10"}, "", 600),
        ({}, "I can give 7.5 hrs per week", 450),
        ({}, "8 hours every week", 480),
        ({}, "gym 3 times a week, 45 minutes", None),
        ({"sessions_per_week": "3"}, "2 hours a day", None),
        ({}, "I work 40 hours a week and want to learn Rust", None),
    ],
)
def test_hours_a_week_are_read_as_a_weekly_limit(facts, said, expected):
    from app.skills.time_preference import weekly_minutes

    assert weekly_minutes(facts, [said]) == expected


@pytest.mark.parametrize(
    ("text", "start", "end", "exact"),
    [
        ("After 7 pm", 19, 23, False),
        ("between 6 and 8 pm", 18, 20, False),
        ("7 am - 9 am", 7, 9, False),
        ("before 9 am", 5, 9, False),
        ("dopahar 2 baje", 14, 16, True),
        ("raat 9 baje", 21, 23, True),
    ],
)
def test_after_before_ranges_and_hindi_day_parts(text, start, end, exact):
    window = parse_window(text)
    assert (window.start, window.end, window.exact) == (time(start), time(end), exact)


@pytest.mark.parametrize("text", ["not mornings", "anything but evenings", "never at night", "raat 12 baje"])
def test_a_refused_part_of_the_day_or_midnight_is_no_window(text):
    assert parse_window(text) is None


def test_a_tapped_answer_counts_whatever_prefix_its_question_id_has():
    # reviewer round 2, P1-1: the clarifier's ids are "q1_time_of_day"; the tap never reached the scheduler
    assert window_from({"q1_time_of_day": "Evening"}).start == time(17)
    assert window_from({"q2_preferred_time": "After 7 pm"}).start == time(19)


def test_an_events_time_the_extractor_copied_is_not_the_session_time():
    # reviewer round 2, P1-2: an exam's 10 am became the study time
    said = ["My licence exam is on 22 Dec at 10 am, I can only study after 8 pm"]
    assert window_from({"time": "10:00"}, {}, said).start == time(20)
    assert window_from({"time_of_day": "10 am"}, {}, said).start == time(20)
    assert window_from({"schedule": "office 10 am to 7 pm"}) is None
    assert window_from({}, {"routine": "sleeps at 11 pm"}) is None
    assert window_from({"time_of_day": "7 pm"}, {}, ["gym after office at 7 pm"]).start == time(19)
    assert window_from({"time_of_day": "6 am"}, {}, ["I want to work out at 6 am"]).start == time(6)


def test_the_study_time_is_read_next_to_an_exam_time():
    said = [
        "The exam is on 22 Dec at 10 am. I can do 1.5 hours on weekdays after 8 pm and 4 hours on Sundays"
    ]
    assert window_from({"time_of_day": "10:00"}, {}, said).start == time(20)
    assert window_from({"time_of_day": "10:00"}, {}, said, read_texts=False) is None
    assert window_from({}, {}, ["anniversary dinner on 19 Dec at 8 pm"]) is None


def test_a_clock_time_in_the_users_words_beats_the_extractors_vaguer_part_of_the_day():
    # G060: "subah 6 baje" extracted as just "morning" put the gym at 07:00
    said = ["kal se gym start karna hai, subah 6 baje, hafte me 3 din"]
    assert window_from({"time_of_day": "morning"}, {}, said).start == time(6)
    assert window_from({"q1_time_of_day": "Evening"}, {}, said).start == time(17)  # a different later choice
    assert window_from({"time_of_day": "morning"}, {}, ["gym in the morning"]).start == time(5)
