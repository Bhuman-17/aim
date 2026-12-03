"""
rate_limit.py — A small "at most N calls per minute" limiter, shared by one process.

Called by: integrations/web_search.py (OPEN_WEB_SEARCHES_PER_MINUTE, PROVIDER_REQUESTS_PER_MINUTE)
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
