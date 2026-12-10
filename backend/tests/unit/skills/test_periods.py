"""skills/periods.py: period labels -> exact [start, end) in the user's time zone."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.skills.periods import Period, period_range

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 4, 15, 30, tzinfo=IST)  # a Friday


def test_examples():
    assert period_range(Period.TODAY, NOW) == (
        datetime(2026, 12, 4, tzinfo=IST),
        datetime(2026, 12, 5, tzinfo=IST),
    )
    assert period_range(Period.THIS_WEEK, NOW)[0] == datetime(2026, 11, 30, tzinfo=IST)
    assert period_range(Period.LAST_WEEK, NOW) == (
        datetime(2026, 11, 23, tzinfo=IST),
        datetime(2026, 11, 30, tzinfo=IST),
    )
    assert period_range(Period.LAST_MONTH, NOW) == (
        datetime(2026, 11, 1, tzinfo=IST),
        datetime(2026, 12, 1, tzinfo=IST),
    )
    assert period_range(Period.THIS_MONTH, datetime(2026, 12, 31, tzinfo=IST))[1] == datetime(
        2027, 1, 1, tzinfo=IST
    )
    assert period_range(Period.NEXT_7_DAYS, NOW) == (NOW, NOW + timedelta(days=7))


def test_last_4_weeks_is_four_whole_weeks_ending_this_sunday():
    start, end = period_range(Period.LAST_4_WEEKS, NOW)
    assert start.weekday() == 0 and start.hour == 0
    assert end - start == timedelta(days=28)
    assert start <= NOW < end


@pytest.mark.parametrize("period", list(Period))
def test_every_label_is_known(period):
    start, end = period_range(period, NOW)
    assert start < end


@given(
    st.datetimes(min_value=datetime(2020, 1, 1), max_value=datetime(2035, 12, 31)),
    st.sampled_from(list(Period)),
)
def test_ranges_are_ordered_and_past_periods_end_by_tomorrow(naive, period):
    now = naive.replace(tzinfo=IST)
    start, end = period_range(period, now)
    assert start < end
    if period not in (
        Period.NEXT_7_DAYS,
        Period.ALL_TIME,
        Period.THIS_WEEK,
        Period.THIS_MONTH,
        Period.LAST_4_WEEKS,
    ):
        assert end <= datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=IST)
