"""
rate_limit.py — A small "at most N calls per minute" limiter, shared by one process.

Called by: integrations/web_search.py (OPEN_WEB_SEARCHES_PER_MINUTE, PROVIDER_REQUESTS_PER_MINUTE),
           core/abuse_guard.py (KeyedRateLimiter: per-IP limits)
Calls:     time.monotonic (or the clock you pass in, for tests)
Tested in: tests/unit/core/test_rate_limit.py

It never sleeps: `try_acquire()` answers yes or no straight away, so a busy minute makes AIm
skip a web search (the plan is built without it) instead of making the user wait.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

WINDOW_SECONDS = 60.0


class RateLimiter:
    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        if per_minute < 1:
            raise ValueError("per_minute must be at least 1")
        self._limit = per_minute
        self._clock = clock
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def try_acquire(self) -> bool:
        """Take one slot if one is free in the last 60 seconds."""
        with self._lock:
            now = self._clock()
            while self._calls and now - self._calls[0] >= WINDOW_SECONDS:
                self._calls.popleft()
            if len(self._calls) >= self._limit:
                return False
            self._calls.append(now)
            return True


class KeyedRateLimiter:
    """Many limiters in one: at most N calls per minute for EACH key (e.g. each IP address).

    `hit(key)` returns 0 when the call may go ahead, or the seconds to wait (for Retry-After).
    Idle keys are dropped once more than `max_keys` are tracked, so memory stays bounded.
    """

    def __init__(
        self, per_minute: int, clock: Callable[[], float] = time.monotonic, max_keys: int = 10_000
    ) -> None:
        if per_minute < 1:
            raise ValueError("per_minute must be at least 1")
        self._limit = per_minute
        self._clock = clock
        self._max_keys = max_keys
        self._calls: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> int:
        with self._lock:
            now = self._clock()
            calls = self._calls.setdefault(key, deque())
            while calls and now - calls[0] >= WINDOW_SECONDS:
                calls.popleft()
            if len(calls) >= self._limit:
                return max(1, int(WINDOW_SECONDS - (now - calls[0])) + 1)
            calls.append(now)
            if len(self._calls) > self._max_keys:
                self._forget_idle(now)
            return 0

    def _forget_idle(self, now: float) -> None:
        for key in [k for k, c in self._calls.items() if not c or now - c[-1] >= WINDOW_SECONDS]:
            del self._calls[key]
