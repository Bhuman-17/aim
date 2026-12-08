"""
redis_store.py — The optional shared Redis (Upstash-compatible rediss://) and its safe fallback.

Called by: integrations/shared_limits.py (daily AI limits, per-minute limits),
           integrations/search_cache.py (web search results)
Calls:     redis-py (only when REDIS_URL is set and REDIS_ENABLED is not false)
Tested in: tests/unit/integrations/test_redis_store.py (fakeredis; never a real server)

Rules:
  * No REDIS_URL (or REDIS_ENABLED=false): `get_redis_store()` returns None and every caller keeps
    its in-memory behaviour, exactly as before Redis existed.
  * Redis down or slow: `RedisStore.run(action, fallback)` returns the fallback's answer instead of
    an error, logs ONE warning, and skips Redis for COOLDOWN_SECONDS so a dead server doesn't add
    a 2-second timeout to every request. The user never sees a Redis error.
  * The URL (it holds the password) is never logged; only the error's type is.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from functools import lru_cache
from typing import Any, TypeVar

import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T")
COOLDOWN_SECONDS = 30.0
TIMEOUT_SECONDS = 2.0


class RedisStore:
    """One Redis client plus a key prefix and a small circuit breaker."""

    def __init__(
        self,
        client: Any,
        prefix: str = "aim:",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.client = client
        self.prefix = prefix
        self._clock = clock
        self._lock = threading.Lock()
        self._skip_until = 0.0

    def key(self, *parts: object) -> str:
        return self.prefix + ":".join(str(p) for p in parts)

    @property
    def available(self) -> bool:
        with self._lock:
            return self._clock() >= self._skip_until

    def run(self, action: Callable[[Any], T], fallback: Callable[[], T]) -> T:
        """`action(client)`, or `fallback()` when Redis is cooling down or fails now."""
        if not self.available:
            return fallback()
        try:
            return action(self.client)
        except (redis.RedisError, OSError) as error:
            with self._lock:
                first = self._clock() >= self._skip_until
                self._skip_until = self._clock() + COOLDOWN_SECONDS
            if first:
                logger.warning(
                    "Redis unavailable (%s): using in-memory fallback for %.0f s",
                    type(error).__name__,
                    COOLDOWN_SECONDS,
                )
            return fallback()


def build_redis_store(settings: Any) -> RedisStore | None:
    if not settings.redis_ready:
        return None
    client = redis.Redis.from_url(
        settings.redis_url,
        socket_timeout=TIMEOUT_SECONDS,
        socket_connect_timeout=TIMEOUT_SECONDS,
        health_check_interval=30,
        decode_responses=True,
    )
    return RedisStore(client, settings.redis_key_prefix)


@lru_cache
def get_redis_store() -> RedisStore | None:
    """The process's one store, or None when Redis is not configured (nothing connects until used)."""
    return build_redis_store(get_settings())
