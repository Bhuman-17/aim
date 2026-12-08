"""
The daily AI limits and per-minute limits in Redis (fakeredis: no real server): they survive a
restart and are shared by processes; with Redis down, the in-memory limits answer and nothing errors.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

import fakeredis
import pytest
import redis

from app.core.errors import UsageLimitError
from app.core.usage_limit import DailyBudget, get_budget
from app.integrations import redis_store
from app.integrations.redis_store import RedisStore
from app.integrations.shared_limits import RedisDailyBudget, SharedRateLimiter, build_rate_limiter

ALICE, BOB = uuid.uuid4(), uuid.uuid4()
NOON = datetime(2026, 12, 8, 6, 30, tzinfo=UTC)  # 12:00 in Asia/Kolkata


class DownRedis:
    """Every command fails the way an unreachable server does."""

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise redis.ConnectionError("connection refused")

        return fail


def budget(server, per_user=3, overall=5, clock=lambda: NOON):
    store = RedisStore(fakeredis.FakeRedis(server=server, decode_responses=True))
    return RedisDailyBudget(store, DailyBudget(per_user, overall, "Asia/Kolkata", clock), clock)


def test_counts_survive_a_restart_and_are_shared():
    server = fakeredis.FakeServer()
    first = budget(server)
    first.charge(ALICE, 2)
    restarted = budget(server)  # a new process (or a second server) sees the same counts
    assert restarted.used(ALICE) == (2, 2)
    restarted.charge(ALICE)
    with pytest.raises(UsageLimitError, match=r"today's AI requests \(3\)"):
        restarted.check(ALICE)
    with pytest.raises(UsageLimitError, match=r"today's AI requests \(3\)"):
        first.charge(ALICE)
    assert first.used(ALICE) == (3, 3)  # the refused call was not recorded


def test_the_app_wide_limit_and_its_message():
    shared = budget(fakeredis.FakeServer(), per_user=10, overall=4)
    shared.charge(ALICE, 3)
    shared.charge(BOB, 1)
    with pytest.raises(UsageLimitError, match="AIm has reached its AI limit"):
        shared.charge(BOB)
    assert shared.used(BOB) == (1, 4)


def test_a_new_day_starts_from_zero_and_keys_expire():
    server = fakeredis.FakeServer()
    today = budget(server)
    today.charge(ALICE, 3)
    tomorrow = budget(server, clock=lambda: NOON + timedelta(days=1))
    assert tomorrow.used(ALICE) == (0, 0)
    tomorrow.charge(ALICE)
    client = fakeredis.FakeRedis(server=server, decode_responses=True)
    ttls = [client.ttl(k) for k in client.keys("aim:ai:*")]
    assert ttls and all(0 < t <= 2 * 24 * 3600 for t in ttls)


def test_zero_means_no_limit_as_before():
    unlimited = budget(fakeredis.FakeServer(), per_user=0, overall=0)
    unlimited.charge(ALICE, 500)
    unlimited.check(ALICE)


def test_redis_down_falls_back_to_memory_with_one_warning(caplog):
    store = RedisStore(DownRedis())
    local = DailyBudget(2, 10, "Asia/Kolkata", lambda: NOON)
    shared = RedisDailyBudget(store, local, lambda: NOON)
    with caplog.at_level(logging.WARNING, logger="app.integrations.redis_store"):
        shared.charge(ALICE)
        shared.charge(ALICE)
        with pytest.raises(UsageLimitError):  # the in-memory limit still protects the budget
            shared.charge(ALICE)
        assert shared.used(ALICE) == (2, 2)
    warnings = [r for r in caplog.records if "Redis unavailable" in r.getMessage()]
    assert len(warnings) == 1  # one warning, then Redis is skipped for the cooldown
    assert "rediss://" not in caplog.text


def test_redis_comes_back_after_the_cooldown():
    now = [0.0]
    server = fakeredis.FakeServer()
    good = fakeredis.FakeRedis(server=server, decode_responses=True)
    store = RedisStore(DownRedis(), clock=lambda: now[0])
    assert store.run(lambda r: r.get("x"), lambda: "fallback") == "fallback"
    store.client = good
    assert store.run(lambda r: "redis", lambda: "fallback") == "fallback"  # still cooling down
    now[0] = redis_store.COOLDOWN_SECONDS + 1
    assert store.run(lambda r: "redis", lambda: "fallback") == "redis"


def test_rate_limits_are_shared_per_minute():
    server = fakeredis.FakeServer()
    t = [600.0]

    def limiter():
        store = RedisStore(fakeredis.FakeRedis(server=server, decode_responses=True))
        return SharedRateLimiter(store, "web-search", 2, clock=lambda: t[0])

    one, two = limiter(), limiter()
    assert one.try_acquire() and two.try_acquire()
    assert not one.try_acquire() and not two.try_acquire()  # both processes share the 2 per minute
    t[0] += 60
    assert one.try_acquire()


def test_rate_limit_with_redis_down_uses_the_local_limiter():
    shared = SharedRateLimiter(RedisStore(DownRedis()), "web-search", 1)
    assert shared.try_acquire() is True
    assert shared.try_acquire() is False


def test_without_redis_everything_is_in_memory_as_before():
    assert type(build_rate_limiter(None, "x", 3)).__name__ == "RateLimiter"
    assert isinstance(get_budget(), DailyBudget)  # tests/conftest.py turns Redis off
