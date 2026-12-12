"""Tests for skills/days_off.py — one test per rule in the module header."""

from datetime import date

import pytest

from app.skills.days_off import days_off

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
