"""
usage_limit.py — The cost guard: how many paid model calls one user, and the whole app, may make per day.

Called by: agents/llm.py (MeteredGateway), services/chat_service.py, services/document_service.py,
           services/insights_service.py, integrations/shared_limits.py (reuses DailyBudget)
Calls:     DailyBudget: nothing outside the standard library (no I/O).
           get_budget: integrations/redis_store.py + integrations/shared_limits.py when Redis is set
Tested in: tests/unit/core/test_usage_limit.py, tests/unit/integrations/test_shared_limits.py

Why: dev and production share one OpenAI key, so a runaway loop or one very busy user could spend
the whole budget. Two daily limits, from settings:
  AI_CALLS_PER_USER_PER_DAY  (default 150)   one user's model calls per day
  AI_CALLS_PER_DAY           (default 1500)  everyone's together, per day (per running process)
0 turns a limit off (refused in production: Settings.production_problems).

What counts as one call: one chat-model answer (any agent: Safety review, Router, Clarifier,
Curriculum, Critic, Insights...) or one embeddings request (a PDF upload is ceil(chunks / 96)
requests). The moderation check is free at OpenAI and is not counted.

The day turns over at midnight in DEFAULT_TIMEZONE. With REDIS_URL set, the counts live in Redis
(integrations/shared_limits.py): they survive restarts and every server process shares them. Without
it, or while Redis is down, they live in this process's memory: a restart starts them again from zero.
Either way the hard cap belongs in the OpenAI project's own budget limit (docs/DEPLOY.md).
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Protocol
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.errors import UsageLimitError

USER_LIMIT_MESSAGE = (
    "You've used today's AI requests ({limit}). They reset at midnight, so I can help again tomorrow. "
    "Your goals, calendar and progress still work as normal."
)
APP_LIMIT_MESSAGE = (
    "AIm has reached its AI limit for today, so I can't answer right now. Please try again tomorrow. "
    "Your goals, calendar and progress still work as normal."
)


class DailyBudget:
    """Thread-safe counters that start again each day. `per_user` / `overall` of 0 mean no limit."""

    def __init__(
        self,
        per_user: int,
        overall: int,
        timezone: str = "UTC",
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if per_user < 0 or overall < 0:
            raise ValueError("limits must be 0 (off) or more")
        self.per_user = per_user
        self.overall = overall
        self.timezone = timezone
        self._tz = ZoneInfo(timezone)
        self._clock = clock
        self._lock = threading.Lock()
        self._day: date | None = None
        self._total = 0
        self._by_user: dict[uuid.UUID, int] = {}

    def _roll(self) -> None:
        today = self._clock().astimezone(self._tz).date()
        if today != self._day:
            self._day, self._total, self._by_user = today, 0, {}

    def _refuse(self, user_id: uuid.UUID, calls: int) -> None:
        if self.per_user and self._by_user.get(user_id, 0) + calls > self.per_user:
            raise UsageLimitError(USER_LIMIT_MESSAGE.format(limit=self.per_user))
        if self.overall and self._total + calls > self.overall:
            raise UsageLimitError(APP_LIMIT_MESSAGE)

    def check(self, user_id: uuid.UUID) -> None:
        """Raise UsageLimitError if this user can't make even one more call today. Records nothing."""
        with self._lock:
            self._roll()
            self._refuse(user_id, 1)

    def charge(self, user_id: uuid.UUID, calls: int = 1) -> None:
        """Record `calls` model calls, or raise UsageLimitError (recording nothing) if that is too many."""
        if calls < 1:
            return
        with self._lock:
            self._roll()
            self._refuse(user_id, calls)
            self._by_user[user_id] = self._by_user.get(user_id, 0) + calls
            self._total += calls

    def used(self, user_id: uuid.UUID) -> tuple[int, int]:
        """(this user's calls today, everyone's calls today)."""
        with self._lock:
            self._roll()
            return self._by_user.get(user_id, 0), self._total


class Budget(Protocol):
    per_user: int
    overall: int

    def check(self, user_id: uuid.UUID) -> None: ...
    def charge(self, user_id: uuid.UUID, calls: int = 1) -> None: ...
    def used(self, user_id: uuid.UUID) -> tuple[int, int]: ...


@lru_cache
def get_budget() -> Budget:
    """The one budget of this process (built from settings on first use): shared in Redis when
    REDIS_URL is set, in memory otherwise (and as Redis's fallback)."""
    from app.integrations.redis_store import get_redis_store
    from app.integrations.shared_limits import RedisDailyBudget

    settings = get_settings()
    local = DailyBudget(
        settings.ai_calls_per_user_per_day, settings.ai_calls_per_day, settings.default_timezone
    )
    store = get_redis_store()
    return RedisDailyBudget(store, local) if store is not None else local
