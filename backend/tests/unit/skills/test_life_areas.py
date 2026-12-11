"""skills/life_areas.py: areas come from the goal's words (never the model), and the balance,
heatmap, streak and forecast numbers are plain arithmetic."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.skills.life_areas import (
    AreaSession,
    AreaWeek,
    area_for,
    area_week,
    balance_warning,
    best_streak,
    clean_names,
    daily_done,
    forecast_finish,
    points_behind,
    streak,
    week_sessions,
)

TZ = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 10, 18, 0, tzinfo=TZ)  # Thursday


@pytest.mark.parametrize(
    ("domain", "title", "playbooks", "area"),
    [
        ("trip", "Solo trip to Dubai", [], "travel"),
        ("exam", "Clear GATE CSE", [], "learning"),
        ("work", "Q4 client deliverable", [], "office"),
        ("fitness", "Run 5K in 8 weeks", [], "fitness"),
        ("wedding", "Sister's wedding", [], "family"),
        ("savings", "Save for a laptop", ["money"], "personal"),
        (None, "Something new", ["exam"], "learning"),
        (None, None, [], "personal"),
    ],
)
def test_area_for(domain, title, playbooks, area):
    assert area_for(domain, playbooks, title) == area


def test_rename_keeps_known_areas_only():
    assert clean_names({"office": "  Work  stuff ", "nope": "x", "travel": "", "family": "Family"}) == {
        "office": "Work stuff"
    }


def s(area, day, minutes, done=0, status="planned"):
    start = datetime(2026, 12, 7, 19, tzinfo=TZ) + timedelta(days=day)
    return AreaSession(area, start, minutes, done, status)


def test_a_busy_office_week_with_slipping_runs_warns():
    sessions = [s("office", d, 120, 120, "done") for d in range(4)] + [
        s("office", 4, 120),
        s("office", 5, 120),
    ]
    sessions += [s("fitness", 0, 30, 0, "missed"), s("fitness", 2, 30, 0, "missed"), s("fitness", 5, 30)]
    week = area_week(sessions, NOW, TZ)
    warning = balance_warning(week)
    assert warning is not None
    assert (warning.busy_area, warning.slipping_area) == ("office", "fitness")
    assert warning.busy_share == 88 and warning.slipping_done == 0 and warning.slipping_due == 60


def test_a_balanced_week_has_no_warning():
    week = [AreaWeek("office", 300, 200, 200), AreaWeek("fitness", 280, 150, 150)]
    assert balance_warning(week) is None
    assert balance_warning([]) is None


def test_heatmap_and_streak():
    today = date(2026, 12, 10)
    sessions = [s("learning", d, 60, 60, "done") for d in (0, 1, 2)]  # 7, 8, 9 Dec
    days = daily_done(sessions, today, TZ)
    assert len(days) == 84 and days[-1] == (today, 0) and days[-2] == (date(2026, 12, 9), 60)
    assert streak(days) == 3  # today not done yet: counts back from yesterday
    assert streak([(today, 0), (today, 0)]) == 0


def test_forecast_finish():
    start, today = date(2026, 12, 1), date(2026, 12, 10)
    assert forecast_finish(1000, 100, start, today) == today + timedelta(days=90)  # 10 min a day
    assert forecast_finish(1000, 0, start, today) is None
    assert forecast_finish(1000, 1000, start, today) is None


def test_best_streak_and_this_weeks_sessions():
    d = date(2026, 12, 1)
    days = [(d, 30), (d, 30), (d, 0), (d, 10), (d, 10), (d, 10), (d, 0)]
    assert best_streak(days) == 3 and best_streak([]) == 0
    # Mon 7 Dec .. Thu 10 Dec 18:00: Mon done, Tue partial, Wed missed, Fri still to come
    sessions = [
        s("office", 0, 60, 60, "done"),
        s("office", 1, 60, 30, "partial"),
        s("fitness", 2, 30, 0, "missed"),
    ]
    sessions += [s("fitness", 4, 30)]
    assert week_sessions(sessions, NOW, TZ) == (2, 3)


def test_points_behind_the_ideal_line():
    assert points_behind(1000, 300, 400) == 30  # should have done 60%, did 30%
    assert points_behind(1000, 700, 400) == -10  # ahead
    assert points_behind(0, 0, 0) == 0 and points_behind(1000, 0, None) == 0
