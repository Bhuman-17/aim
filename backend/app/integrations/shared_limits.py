"""
shared_limits.py — The daily AI limits and per-minute limits, kept in Redis when it is available.

Called by: core/usage_limit.py (get_budget), integrations/web_search.py (rate limits)
Calls:     integrations/redis_store.py, core/usage_limit.py (DailyBudget), core/rate_limit.py
Tested in: tests/unit/integrations/test_shared_limits.py (fakeredis, and a Redis that is down)

Same questions, same answers and the same messages as the in-memory versions; the counts just live
in Redis, so they survive restarts and are shared by every server process. Whenever Redis can't
answer, the in-memory version answers instead (redis_store.RedisStore.run), so a Redis outage
never blocks a user; it only means counting starts again in memory until Redis is back.

Keys (with REDIS_KEY_PREFIX in front, default "aim:"):
  ai:<YYYY-MM-DD>:all          everyone's model calls that day (in DEFAULT_TIMEZONE); kept 2 days
  ai:<YYYY-MM-DD>:u:<user id>  one user's model calls that day; kept 2 days
  rl:<name>:<minute number>    calls in that clock minute; kept 2 minutes
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.errors import UsageLimitError
from app.core.rate_limit import RateLimiter
from app.core.usage_limit import APP_LIMIT_MESSAGE, USER_LIMIT_MESSAGE, DailyBudget
from app.integrations.redis_store import RedisStore

DAY_KEY_SECONDS = 2 * 24 * 3600
MINUTE_KEY_SECONDS = 120


class RedisDailyBudget:
    """DailyBudget's check / charge / used, counted in Redis. `fallback` answers when Redis can't."""

    def __init__(
        self,
        store: RedisStore,
        fallback: DailyBudget,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        kind: str = "ai",  # the key prefix: "ai" model calls, "voice" spoken characters
    ) -> None:
        self.kind = kind
        self.store = store
        self.fallback = fallback
        self.per_user = fallback.per_user
        self.overall = fallback.overall
        self._tz = ZoneInfo(fallback.timezone)
        self._clock = clock

    def _keys(self, user_id: uuid.UUID) -> tuple[str, str]:
        day = self._clock().astimezone(self._tz).date().isoformat()
        return self.store.key(self.kind, day, "u", user_id), self.store.key(self.kind, day, "all")

    def _refuse(self, mine: int, everyone: int) -> None:
        if self.per_user and mine > self.per_user:
            raise UsageLimitError(USER_LIMIT_MESSAGE.format(limit=self.per_user))
        if self.overall and everyone > self.overall:
            raise UsageLimitError(APP_LIMIT_MESSAGE)

    def check(self, user_id: uuid.UUID) -> None:
        """Raise UsageLimitError if this user can't make even one more call today. Records nothing."""
        counts = self.store.run(lambda r: _ints(r.mget(*self._keys(user_id))), lambda: None)
        if counts is None:
            self.fallback.check(user_id)
            return
        self._refuse(counts[0] + 1, counts[1] + 1)

    def charge(self, user_id: uuid.UUID, calls: int = 1) -> None:
        """Record `calls` model calls, or raise UsageLimitError (recording nothing) if that is too many."""
        if calls < 1:
            return
        mine_key, all_key = self._keys(user_id)

        def add(r: Any) -> tuple[int, int]:
            pipe = r.pipeline(transaction=True)
            pipe.incrby(mine_key, calls)
            pipe.incrby(all_key, calls)
            pipe.expire(mine_key, DAY_KEY_SECONDS)
            pipe.expire(all_key, DAY_KEY_SECONDS)
            mine, everyone, _, _ = pipe.execute()
            return int(mine), int(everyone)

        counts = self.store.run(add, lambda: None)
        if counts is None:
            self.fallback.charge(user_id, calls)
            return
        try:
            self._refuse(*counts)
        except UsageLimitError:
            self.store.run(lambda r: _undo(r, mine_key, all_key, calls), lambda: None)  # record nothing
            raise

    def used(self, user_id: uuid.UUID) -> tuple[int, int]:
        """(this user's calls today, everyone's calls today)."""
        counts = self.store.run(lambda r: _ints(r.mget(*self._keys(user_id))), lambda: None)
        return counts if counts is not None else self.fallback.used(user_id)


class SharedRateLimiter:
    """RateLimiter.try_acquire, counted per clock minute in Redis; the local limiter when Redis can't."""

    def __init__(
        self,
        store: RedisStore,
        name: str,
        per_minute: int,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if per_minute < 1:
            raise ValueError("per_minute must be at least 1")
        self.store = store
        self.name = name
        self._limit = per_minute
        self._clock = clock
        self.fallback = RateLimiter(per_minute)

    def try_acquire(self) -> bool:
        key = self.store.key("rl", self.name, int(self._clock() // 60))

        def take(r: Any) -> bool:
            pipe = r.pipeline(transaction=True)
            pipe.incr(key)
            pipe.expire(key, MINUTE_KEY_SECONDS)
            count, _ = pipe.execute()
            return int(count) <= self._limit

        return self.store.run(take, self.fallback.try_acquire)


def build_rate_limiter(
    store: RedisStore | None, name: str, per_minute: int
) -> RateLimiter | SharedRateLimiter:
    return SharedRateLimiter(store, name, per_minute) if store is not None else RateLimiter(per_minute)


def _ints(values: list[Any]) -> tuple[int, int]:
    return int(values[0] or 0), int(values[1] or 0)


def _undo(r: Any, mine_key: str, all_key: str, calls: int) -> None:
    pipe = r.pipeline(transaction=True)
    pipe.decrby(mine_key, calls)
    pipe.decrby(all_key, calls)
    pipe.execute()
