"""
runtime.py — Everything an evaluation run shares: the fixed clock, the cost meter and hard spend cap,
the metered model gateway, the dev-database sessions for test users, and the fixture seeders.

Called by: evaluation/run_evals.py, aim_eval/golden.py, aim_eval/features.py, aim_eval/judge.py
Calls:     the backend app (app.*), langchain-openai, SQLAlchemy (dev database, pilot_app role)
Tested in: backend/tests/unit/evals/test_eval_scoring.py (cost meter); the runs themselves

Rules:
  * The fixed clock is 2026-12-09T10:00:00+05:30 (evaluation/README.md). Every UserContext is a
    FixedContext, so services see that moment as "now"; agents get it as AgentDeps.today.
  * Every model call goes through CostMeter.guard() first: once the run's cap is reached the call
    raises BudgetExceeded and the item is recorded as "skipped: budget" (never a silent pass).
  * Every item runs as fresh test users ("test|eval-..." auth_sub) inside ONE transaction on the dev
    database, as the pilot_app role (row-level security on), and the transaction is ROLLED BACK at the
    end, so nothing is left behind. cleanup_leftovers() double-checks as the owner role.
  * Only the Neon DEV host is accepted (ep-bitter-band); anything else stops the run.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from langchain_core.callbacks import BaseCallbackHandler
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user

TZ = ZoneInfo("Asia/Kolkata")
FIXED_NOW = datetime(2026, 12, 9, 10, 0, tzinfo=TZ)  # Wednesday
FIXED_TODAY: date = FIXED_NOW.date()
DEV_HOST_MARK = "ep-bitter-band"

# USD per 1M tokens (OpenAI list prices; cached input billed at the cached rate).
PRICES = {
    "gpt-5-mini": {"in": 0.25, "cached": 0.025, "out": 2.00},
    "gpt-5-nano": {"in": 0.05, "cached": 0.005, "out": 0.40},
    # gpt-5-mini / gpt-5-nano were retired (12 Dec 2026); the app and the judge now use these.
    "gpt-5.4-mini": {"in": 0.75, "cached": 0.075, "out": 4.50},
    "gpt-5.4-nano": {"in": 0.20, "cached": 0.020, "out": 1.25},
    "text-embedding-3-small": {"in": 0.02, "cached": 0.02, "out": 0.0},
}
JUDGE_MODEL = "gpt-5.4-nano"


class BudgetExceeded(RuntimeError):
    """The run's spend cap would be passed: stop calling the model."""


@dataclass
class CostMeter:
    cap_usd: float
    spent_usd: float = 0.0
    calls: int = 0
    tokens: dict[str, dict[str, int]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def guard(self, reserve_usd: float = 0.0) -> None:
        with self._lock:
            if self.spent_usd + reserve_usd >= self.cap_usd:
                raise BudgetExceeded(f"spend cap ${self.cap_usd:.2f} reached (${self.spent_usd:.3f} spent)")

    def add(self, model: str, input_tokens: int, output_tokens: int, cached_tokens: int = 0) -> None:
        price = PRICES.get(model) or PRICES["gpt-5-mini"]
        fresh = max(0, input_tokens - cached_tokens)
        cost = (fresh * price["in"] + cached_tokens * price["cached"] + output_tokens * price["out"]) / 1e6
        with self._lock:
            self.spent_usd += cost
            self.calls += 1
            t = self.tokens.setdefault(model, {"input": 0, "cached": 0, "output": 0, "calls": 0})
            t["input"] += input_tokens
            t["cached"] += cached_tokens
            t["output"] += output_tokens
            t["calls"] += 1

    def summary(self) -> dict[str, Any]:
        with self._lock:
            return {
                "spent_usd": round(self.spent_usd, 4),
                "cap_usd": self.cap_usd,
                "calls": self.calls,
                "tokens": {k: dict(v) for k, v in self.tokens.items()},
            }


class UsageCallback(BaseCallbackHandler):
    """Adds the token usage of every chat-model answer to the meter."""

    def __init__(self, meter: CostMeter, default_model: str) -> None:
        self.meter = meter
        self.default_model = default_model

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        model = ((response.llm_output or {}).get("model_name") or self.default_model).lower()
        model = next((name for name in PRICES if model.startswith(name)), self.default_model)
        for generations in response.generations:
            for generation in generations:
                usage = getattr(getattr(generation, "message", None), "usage_metadata", None) or {}
                if not usage:
                    continue
                cached = int((usage.get("input_token_details") or {}).get("cache_read") or 0)
                self.meter.add(
                    model, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)), cached
                )


def metered_openai_gateway(settings: Any, callbacks: list[Any], usage: UsageCallback) -> Any:
    """The app's OpenAIGateway, but the usage counter also sees UNTRACED calls (the Safety Gate keeps
    trace=False, so its text still never reaches Langfuse; only the token counts are read here)."""
    from langchain_core.messages import SystemMessage

    from app.agents.llm import OpenAIGateway

    class _Gateway(OpenAIGateway):
        def structured(self, tier: Any, schema: Any, system: str, messages: Any, trace: bool = True) -> Any:
            runnable = self._models[tier].with_structured_output(schema)
            config = {"callbacks": [*(self._callbacks if trace else []), usage], "run_name": schema.__name__}
            result = runnable.invoke([SystemMessage(system), *messages], config=config)
            if not isinstance(result, schema):
                raise TypeError(f"Model did not return a {schema.__name__}")
            return result

    return _Gateway(settings, callbacks)


class EvalGateway:
    """The app's real OpenAIGateway behind the spend cap, counting calls (to prove "no model call")."""

    def __init__(self, inner: Any, meter: CostMeter) -> None:
        self._inner = inner
        self._meter = meter
        self._lock = threading.Lock()
        self.calls_by_thread: dict[int, int] = {}

    def structured(self, tier: Any, schema: Any, system: str, messages: Any, trace: bool = True) -> Any:
        self._meter.guard()
        with self._lock:
            key = threading.get_ident()
            self.calls_by_thread[key] = self.calls_by_thread.get(key, 0) + 1
        return self._inner.structured(tier, schema, system, messages, trace)

    def moderate(self, text_: str) -> Any:
        return self._inner.moderate(text_)  # free at OpenAI

    def calls_here(self) -> int:
        with self._lock:
            return self.calls_by_thread.get(threading.get_ident(), 0)


class CountingEmbedder:
    """The app's OpenAI embedder, with an estimated cost (4 characters ~ 1 token)."""

    def __init__(self, inner: Any, meter: CostMeter) -> None:
        self._inner = inner
        self._meter = meter

    def embed(self, texts: list[str]) -> list[list[float]]:
        self._meter.guard()
        vectors = self._inner.embed(texts)
        self._meter.add("text-embedding-3-small", sum(len(t) for t in texts) // 4 + 1, 0)
        return vectors


@dataclass(frozen=True)
class FixedContext(UserContext):
    """A UserContext whose clock is stopped at the evaluation's fixed moment."""

    fixed_now: datetime = FIXED_NOW

    def now(self) -> datetime:
        return self.fixed_now.astimezone(self.tz)


# ---------------------------------------------------------------- database
_engine: Engine | None = None


def owner_url() -> str:
    url = get_settings().db_migration_url or ""
    if DEV_HOST_MARK not in url:
        raise SystemExit("Refusing to run: DB_MIGRATION_URL is not the Neon DEV branch (ep-bitter-band).")
    if "postgresql+psycopg://" not in url:
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(owner_url(), pool_size=6, max_overflow=4, pool_pre_ping=True)
        add_connect_retry(_engine)
    return _engine


class World:
    """The test users of ONE item, sharing one transaction (rolled back when the item ends)."""

    def __init__(self, db: Session, label: str) -> None:
        self.db = db
        self.label = label
        self.tag = uuid.uuid4().hex[:8]
        self.users: dict[str, uuid.UUID] = {}

    def user(self, name: str, email: str | None = None, terms: bool = True) -> FixedContext:
        if name not in self.users:
            sub = f"test|eval-{self.label}-{name}-{self.tag}"
            self.users[name] = get_or_create_user_id(self.db, sub, email, name.title())
            set_current_user(self.db, self.users[name])
            if terms:
                self.db.execute(
                    text("UPDATE users SET terms_accepted_at = :t WHERE id = :u"),
                    {"t": FIXED_NOW - timedelta(days=60), "u": self.users[name]},
                )
        return self.as_(name)

    def as_(self, name: str) -> FixedContext:
        set_current_user(self.db, self.users[name])
        return FixedContext(db=self.db, user_id=self.users[name])

    def opener(self, name: str) -> Any:
        """open_ctx for the services: always this transaction, never a commit."""

        @contextmanager
        def open_ctx() -> Iterator[FixedContext]:
            yield self.as_(name)

        return open_ctx


@contextmanager
def world(label: str) -> Iterator[World]:
    with Session(engine()) as db:
        db.execute(text("SET LOCAL ROLE pilot_app"))
        try:
            yield World(db, label)
        finally:
            db.rollback()


def cleanup_leftovers() -> int:
    """Owner role: remove any eval test user a crashed run might have left (normally none)."""
    with engine().begin() as conn:
        ids = [r[0] for r in conn.execute(text("SELECT id FROM users WHERE auth_sub LIKE 'test|eval-%'"))]
    return len(ids)


# ---------------------------------------------------------------- fixtures
WORK_DAYS = "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"


def set_preferences(ctx: UserContext, start: time, end: time, per_day: int = 3, mode: str = "ask") -> None:
    from app.repositories import user_repository

    prefs = user_repository.get_preferences(ctx.db, ctx.user_id)
    if prefs is not None:
        prefs.day_start, prefs.day_end, prefs.work_weekdays = start, end, list(range(7))
        prefs.max_sessions_per_day, prefs.approval_mode, prefs.focus_level = per_day, mode, "medium"
        ctx.db.flush()


def add_event(
    ctx: UserContext,
    title: str,
    start: datetime,
    end: datetime,
    recurrence: str | None = None,
    kind: str = "fixed",
) -> Any:
    from app.schemas.event_schemas import EventCreate
    from app.services import calendar_service

    return calendar_service.add_event(
        ctx, EventCreate(title=title, starts_at=start, ends_at=end, recurrence=recurrence, kind=kind)
    )


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), TZ)


def seed_default_week(ctx: UserContext) -> None:
    """calendar_fixture "default_week": free 07:00-22:30 every day, a fixed office day Mon-Fri
    09:30-18:00 (repeating), up to 3 sessions a day, ask before moving anything."""
    set_preferences(ctx, time(7, 0), time(22, 30))
    monday = FIXED_TODAY - timedelta(days=FIXED_TODAY.weekday())
    add_event(ctx, "Office", at(monday, 9, 30), at(monday, 18, 0), WORK_DAYS)


def seed_goal(
    ctx: UserContext,
    title: str,
    sessions: list[tuple[datetime, int, str]] | None = None,
    deadline_days: int = 60,
    est_minutes: int = 600,
    created_days_ago: int = 0,
    shape: str = "effort",
) -> Any:
    """A planned goal with one step and the given sessions (start, minutes, status)."""
    from app.models.goal import Goal, GoalStatus
    from app.models.step import Step
    from app.models.work_session import WorkSession
    from app.repositories import user_repository

    space = user_repository.get_personal_space(ctx.db, ctx.user_id)
    goal = Goal(
        space_id=space.id,
        created_by=ctx.user_id,
        domain="eval",
        plan_shape=shape,
        title=title,
        deadline=FIXED_NOW + timedelta(days=deadline_days),
        priority="medium",
        importance="normal",
        priority_score=50,
        status=GoalStatus.PLANNED,
    )
    ctx.db.add(goal)
    ctx.db.flush()
    if created_days_ago:
        ctx.db.execute(
            text("UPDATE goals SET created_at = :c WHERE id = :g"),
            {"c": FIXED_NOW - timedelta(days=created_days_ago), "g": goal.id},
        )
    step = Step(goal_id=goal.id, position=1, title=f"{title}: work", size="large", est_minutes=est_minutes)
    ctx.db.add(step)
    ctx.db.flush()
    for start, minutes, status in sessions or []:
        ctx.db.add(
            WorkSession(
                step_id=step.id,
                user_id=ctx.user_id,
                starts_at=start,
                ends_at=start + timedelta(minutes=minutes),
                status=status,
                actual_minutes=minutes if status == "done" else None,
            )
        )
    ctx.db.flush()
    return goal
