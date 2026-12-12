"""Tests for skills/days_off.py — one test per rule in the module header."""

from datetime import date

import pytest

from app.skills.days_off import days_off, separate_days, unclear_days

WED = date(2026, 12, 9)  # a Wednesday


@pytest.mark.parametrize(
    ("text", "first", "last"),
    [
        ("I'm sick Tue–Wed, reshuffle everything", date(2026, 12, 15), date(2026, 12, 16)),
        ("off Friday to Sunday", date(2026, 12, 11), date(2026, 12, 13)),
        ("sick thursday and friday", date(2026, 12, 10), date(2026, 12, 11)),
        ("fever, tue-wed off", date(2026, 12, 15), date(2026, 12, 16)),
    ],
)
def test_two_days_joined_are_a_range(text, first, last):
    assert days_off(text, WED) == (first, last)


def test_a_weekday_is_its_next_date_and_today_counts():
    assert days_off("I'm sick Wednesday", WED) == (WED, WED)
    assert days_off("can't do Monday", WED) == (date(2026, 12, 14), date(2026, 12, 14))


def test_today_tomorrow_and_day_after():
    assert days_off("I'm sick today, clear everything", WED) == (WED, WED)
    assert days_off("clear tomorrow", WED) == (date(2026, 12, 10), date(2026, 12, 10))
    assert days_off("off day after tomorrow", WED) == (date(2026, 12, 11), date(2026, 12, 11))


def test_till_alone_runs_from_today():
    assert days_off("can't do anything till Friday", WED) == (WED, date(2026, 12, 11))


def test_a_last_day_before_the_first_wraps_to_next_week():
    assert days_off("away Sat to Mon", WED) == (date(2026, 12, 12), date(2026, 12, 14))


def test_no_day_named_or_too_long_gives_none():
    assert days_off("I missed two days, what now?", WED) is None
    assert days_off("cancel the rest", WED) is None
    assert days_off("I'm ill", WED) is None  # no stray match inside other words
    assert days_off("my monitor broke", WED) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I'm sick and have a test on Monday, clear today", (WED, WED)),
        ("sick since Monday, clear today", (WED, WED)),
        ("I have fever. Move everything to Sunday", None),
        ("I sat all day, sick, clear everything", None),
        ("I've been sick for 3 days, clear everything", None),
    ],
)
def test_a_day_about_something_else_is_not_a_day_off(text, expected):
    assert days_off(text, WED) == expected


@pytest.mark.parametrize(
    ("text", "first", "last"),
    [
        ("sick for the next 3 days", WED, date(2026, 12, 11)),
        ("I'm away for two days", WED, date(2026, 12, 10)),
        ("I'm sick this week", WED, date(2026, 12, 13)),
        ("travelling next week, clear it", date(2026, 12, 14), date(2026, 12, 20)),
        ("off Tue, Wed and Thu", date(2026, 12, 15), date(2026, 12, 17)),
        ("clear my classes on Tuesday", date(2026, 12, 15), date(2026, 12, 15)),
        ("I'm off on Sat", date(2026, 12, 12), date(2026, 12, 12)),
    ],
)
def test_spans_lists_and_weeks(text, first, last):
    assert days_off(text, WED) == (first, last)


@pytest.mark.parametrize(
    ("text", "first", "last"),
    [
        ("I was ill on Monday and still feel weak. Clear today's sessions", WED, WED),
        ("not well, I'll be back on Monday", WED, date(2026, 12, 13)),
        ("off 15-17 Dec, reshuffle", date(2026, 12, 15), date(2026, 12, 17)),
        ("travelling from the 15th to the 17th", date(2026, 12, 15), date(2026, 12, 17)),
        ("away 30 Dec to 2 Jan", date(2026, 12, 30), date(2027, 1, 2)),
        ("can't work on 20 December", date(2026, 12, 20), date(2026, 12, 20)),
        ("kal aur parso bimar rahunga", date(2026, 12, 10), date(2026, 12, 11)),
        ("away this weekend", date(2026, 12, 12), date(2026, 12, 13)),
        ("off from Friday for 3 days", date(2026, 12, 11), date(2026, 12, 13)),
    ],
)
def test_dates_hindi_days_weekends_and_coming_back(text, first, last):
    assert days_off(text, WED) == (first, last)


@pytest.mark.parametrize(
    "text", ["Except Friday I'm away this week", "I'm ill but Friday is fine", "I'm off Tue and Thu"]
)
def test_days_that_cannot_be_read_safely_are_asked_about_not_guessed(text):
    assert days_off(text, WED) is None and unclear_days(text)


def test_a_plain_clear_my_day_is_not_unclear():
    for text in (
        "I'm ill, clear everything",
        "cancel the rest of today",
        "I've been sick for 3 days, clear it",
    ):
        assert days_off(text, WED) == (WED, WED) or not unclear_days(text)


def test_separate_days_are_each_named_when_there_is_no_doubt():
    mon, tue, thu = date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 17)
    assert separate_days("I'm off Tue and Thu", mon) == (tue, thu)
    assert separate_days("off on Mon, Wed and Fri", mon) == (mon, date(2026, 12, 16), date(2026, 12, 18))
    for text in (
        "off Tue and Thu except Thu",
        "off Tue and Thu, back on Friday",
        "off Tue and Thu this week, and the 20th",
        "I'm off Tue",
        "clear my day",
    ):
        assert separate_days(text, mon) == ()
    assert separate_days("I'm off Tue and Thu", WED) == ()  # tomorrow or next week? ask
