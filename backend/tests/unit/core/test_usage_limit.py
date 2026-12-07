"""
Cost guard (core/usage_limit.py): daily per-user and app-wide limits on paid model calls, and how a
used-up limit reaches the user: a calm chat reply, or a friendly 429 for upload and the Ask box.
No OpenAI calls: fake gateways and a fake embedder.
"""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.agents.llm import MeteredGateway, Tier
from app.agents.schemas import SafetyVerdict, Verdict
from app.core.config import Settings
from app.core.errors import UsageLimitError
from app.core.usage_limit import APP_LIMIT_MESSAGE, DailyBudget
from app.core.user_context import UserContext
from app.schemas.chat_schemas import ChatMessageIn
from app.services import chat_service, document_service, insights_service
from tests.fakes.fake_embedder import FakeEmbedder
from tests.fakes.fake_llm import FakeLlm, FakeSearch
from tests.fakes.fake_pdf import make_pdf
from tests.unit.services.test_chat_service import env, events  # noqa: F401  (the chat fixture)

ANN, BEN = uuid.uuid4(), uuid.uuid4()


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def test_each_user_has_their_own_daily_limit():
    budget = DailyBudget(per_user=3, overall=100)
    budget.charge(ANN, 3)
    with pytest.raises(UsageLimitError) as used_up:
        budget.charge(ANN)
    assert "today's AI requests (3)" in used_up.value.message and "still work" in used_up.value.message
    assert used_up.value.status_code == 429 and used_up.value.code == "limit_reached"
    budget.charge(BEN)  # someone else is not affected
    assert budget.used(ANN) == (3, 4) and budget.used(BEN) == (1, 4)


def test_the_whole_app_has_a_daily_limit_too():
    budget = DailyBudget(per_user=100, overall=5)
    budget.charge(ANN, 4)
    budget.charge(BEN)
    with pytest.raises(UsageLimitError) as used_up:
        budget.charge(BEN)
    assert used_up.value.message == APP_LIMIT_MESSAGE


def test_a_batch_that_does_not_fit_is_refused_whole_and_not_recorded():
    budget = DailyBudget(per_user=5, overall=100)
    budget.charge(ANN, 3)
    with pytest.raises(UsageLimitError):
        budget.charge(ANN, 3)
    assert budget.used(ANN) == (3, 3)
    budget.charge(ANN, 2)  # what still fits is fine


def test_check_records_nothing_and_counts_start_again_at_local_midnight():
    clock = Clock(datetime(2026, 12, 7, 18, 0, tzinfo=UTC))  # 23:30 in India
    budget = DailyBudget(per_user=1, overall=10, timezone="Asia/Kolkata", clock=clock)
    budget.check(ANN)
    budget.charge(ANN)
    with pytest.raises(UsageLimitError):
        budget.check(ANN)
    clock.now += timedelta(minutes=31)  # 00:01 the next day in India (still 7 Dec in UTC)
    budget.check(ANN)
    assert budget.used(ANN) == (0, 0)


def test_zero_means_no_limit_and_negative_is_refused():
    budget = DailyBudget(per_user=0, overall=0)
    budget.charge(ANN, 10_000)
    with pytest.raises(ValueError):
        DailyBudget(per_user=-1, overall=0)


def test_production_refuses_a_switched_off_guard():
    base = dict(
        app_env="production",
        auth_mode="auth0",
        auth0_domain="aim.eu.auth0.com",
        api_audience="https://api.aim.example",
        frontend_url="https://aim.example",
        db_url="postgresql+psycopg://pilot_app:x@db.example:5432/aim",
        db_migration_url="postgresql+psycopg://pilot_owner:y@db.example:5432/aim",
        openai_api_key="sk-test",
    )
    assert Settings(_env_file=None, **base).production_problems() == []  # type: ignore[call-arg]
    off = Settings(_env_file=None, ai_calls_per_day=0, **base)  # type: ignore[call-arg]
    assert any("AI_CALLS_PER_DAY" in p for p in off.production_problems())
    assert Settings(_env_file=None).ai_calls_per_user_per_day == 150  # type: ignore[call-arg]
    assert Settings(_env_file=None).ai_calls_per_day == 1500  # type: ignore[call-arg]


def test_metered_gateway_counts_answers_not_moderation_and_stops_before_calling():
    llm = FakeLlm({"SafetyVerdict": [SafetyVerdict(verdict=Verdict.ALLOW)] * 3})
    budget = DailyBudget(per_user=2, overall=100)
    gateway = MeteredGateway(llm, budget, ANN)
    for _ in range(5):
        gateway.moderate("hello")
    gateway.structured(Tier.SMART, SafetyVerdict, "s", [])
    gateway.structured(Tier.SMART, SafetyVerdict, "s", [])
    with pytest.raises(UsageLimitError):
        gateway.structured(Tier.SMART, SafetyVerdict, "s", [])
    assert len(llm.calls) == 2  # the third was never sent
    assert budget.used(ANN) == (2, 2)


def test_chat_says_so_calmly_when_the_limit_runs_out_mid_conversation(env, monkeypatch):  # noqa: F811
    budget = DailyBudget(per_user=2, overall=100)
    monkeypatch.setattr(chat_service, "get_budget", lambda: budget)
    out = events(chat_service.stream_message(env.open_ctx, ChatMessageIn(message="Crack GATE"), **env.kwargs))
    assert out[-1][0] == "message" and "today's AI requests (2)" in out[-1][1]["text"]
    assert all(name != "error" for name, _ in out)


def test_chat_with_the_limit_already_used_makes_no_model_call(env, monkeypatch):  # noqa: F811
    budget = DailyBudget(per_user=1, overall=100)
    budget.charge(chat_service_user(env))
    monkeypatch.setattr(chat_service, "get_budget", lambda: budget)
    calls_before = len(env.llm.calls)
    out = events(chat_service.stream_message(env.open_ctx, ChatMessageIn(message="hi"), **env.kwargs))
    assert out == [("message", {"text": out[0][1]["text"]})] and "tomorrow" in out[0][1]["text"]
    assert len(env.llm.calls) == calls_before


def chat_service_user(env) -> uuid.UUID:  # noqa: F811
    with env.open_ctx() as ctx:
        return ctx.user_id


def test_upload_is_refused_whole_before_embedding_when_it_does_not_fit(monkeypatch):
    user = uuid.uuid4()

    @contextmanager
    def open_ctx():
        yield UserContext(db=None, user_id=user)  # type: ignore[arg-type]

    target = SimpleNamespace(space_id=uuid.uuid4(), goal_id=None)
    monkeypatch.setattr(document_service, "_check_target", lambda ctx, goal: target)
    budget = DailyBudget(per_user=1, overall=100)
    monkeypatch.setattr(document_service, "get_budget", lambda: budget)
    embedder = FakeEmbedder()
    many_pages = make_pdf([f"Page {n}: " + "dynamic programming and graphs. " * 120 for n in range(1, 120)])
    with pytest.raises(UsageLimitError):
        document_service.upload(open_ctx, "notes.pdf", many_pages, embedder=lambda: embedder)
    assert embedder.calls == []  # nothing was embedded, so nothing was paid for
    assert budget.used(user) == (0, 0)


def test_the_ask_box_answers_with_a_friendly_429_when_used_up(monkeypatch):
    user = uuid.uuid4()
    monkeypatch.setattr(
        insights_service.user_repository,
        "get_user",
        lambda db, uid: SimpleNamespace(terms_accepted_at=datetime(2026, 12, 1, tzinfo=UTC)),
    )

    @contextmanager
    def open_ctx():
        yield UserContext(db=None, user_id=user)  # type: ignore[arg-type]

    budget = DailyBudget(per_user=100, overall=1)
    budget.charge(uuid.uuid4())  # someone else used the app's last call
    monkeypatch.setattr(insights_service, "get_budget", lambda: budget)
    llm = FakeLlm({})
    with pytest.raises(UsageLimitError) as used_up:
        insights_service.ask(open_ctx, "How much did I study last week?", lambda: llm, FakeSearch)
    assert used_up.value.message == APP_LIMIT_MESSAGE and llm.calls == []
