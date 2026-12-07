"""Tests for core/rate_limit.py."""

import pytest

from app.core.rate_limit import RateLimiter


def test_allows_up_to_the_limit_then_waits_for_the_window():
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])
    assert limiter.try_acquire() and limiter.try_acquire()
    assert not limiter.try_acquire()
    now[0] = 59.9
    assert not limiter.try_acquire()
    now[0] = 60.0
    assert limiter.try_acquire()


def test_limit_must_be_positive():
    with pytest.raises(ValueError):
        RateLimiter(0)
