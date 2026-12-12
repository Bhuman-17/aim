"""services/insights_service.py: facts written by code, the Ask box passes the Safety Gate first."""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.agents.schemas import InsightAnswer, InsightChoice, SafetyVerdict, Verdict
from app.core.disclaimers import REFUSAL
from app.core.errors import ValidationFailedError
from app.core.user_context import UserContext
from app.guardrails.sql_guard import GuardedResult
from app.services import insights_service
from app.services.insights_service import facts_for, minutes_text
from tests.fakes.fake_llm import FakeLlm, FakeSearch

IST = ZoneInfo("Asia/Kolkata")
USER = uuid.UUID("11111111-1111-1111-1111-111111111111")


def test_minutes_text():
    assert [minutes_text(m) for m in (0, 45, 60, 200)] == ["0 min", "45 min", "1 h", "3 h 20 min"]


def test_facts_for_each_query():
    assert facts_for(
        "time_done",
        [{"minutes_done": 200, "minutes_booked": 300, "sessions_done": 4, "sessions_booked": 6}],
        False,
        IST,
    ) == [
        "Time done: 3 h 20 min of 5 h booked (67%)",
        "Sessions done: 4 of 6 (completion rate 67%)",
    ]
    weeks = [
        {"week_of": "16 Nov", "minutes_done": 0, "minutes_booked": 0},
        {"week_of": "23 Nov", "minutes_done": 90, "minutes_booked": 120},
        {"week_of": "30 Nov", "minutes_done": 60, "minutes_booked": 60},
    ]
    assert facts_for("time_by_week", weeks, False, IST) == [
        "Week of 16 Nov: 0 min done of 0 min planned",
        "Week of 23 Nov: 1 h 30 min done of 2 h planned (75%)",
        "Week of 30 Nov: 1 h done of 1 h planned (100%)",
    ]
    assert facts_for("time_done", [{"sessions_booked": 0}], False, IST) == []
    assert facts_for(
        "time_by_goal", [{"goal": "GATE", "minutes_done": 90, "minutes_booked": 120}], True, IST
    ) == [
        "GATE: 1 h 30 min done of 2 h booked",
        "(only the first 1 shown)",
    ]
    assert facts_for("missed_sessions", [{"goal": "Run", "missed": 2, "partly_done": 1}], False, IST) == [
        "Run: 2 missed, 1 partly done"
    ]
    first = datetime(2026, 12, 5, 4, 30, tzinfo=UTC)  # 10:00 IST
    assert facts_for(
        "upcoming_sessions", [{"goal": "Run", "sessions": 3, "minutes": 90, "first_start": first}], False, IST
    ) == ["Run: 3 sessions, 1 h 30 min, first on Sat 5 Dec at 10:00"]


@pytest.fixture()
def env(monkeypatch):
    user = SimpleNamespace(terms_accepted_at=datetime(2026, 12, 1, tzinfo=UTC))
    monkeypatch.setattr(insights_service.user_repository, "get_user", lambda db, uid: user)
    runs = []

    def run_query(db, name, start, end, zone):
        runs.append((name, start, end, zone))
        return GuardedResult(
            [{"minutes_done": 60, "minutes_booked": 120, "sessions_done": 1, "sessions_booked": 2}], False
        )

    monkeypatch.setattr(insights_service.insights_repository, "run_query", run_query)

    @contextmanager
    def open_ctx():
        yield UserContext(db=None, user_id=USER)  # type: ignore[arg-type]

    return SimpleNamespace(open_ctx=open_ctx, runs=runs)


def test_ask_box_runs_the_gate_then_the_guarded_query(env):
    llm = FakeLlm(
        {
            "SafetyVerdict": [SafetyVerdict(verdict=Verdict.ALLOW)],
            "InsightChoice": [InsightChoice(query="time_done", period="last_week")],
            "InsightAnswer": [InsightAnswer(text="Last week: 1 h of 2 h booked.")],
        }
    )
    answer = insights_service.ask(env.open_ctx, "How much did I study last week?", lambda: llm, FakeSearch)
    assert answer == "Last week: 1 h of 2 h booked."
    name, start, end, zone = env.runs[0]
    assert name == "time_done" and zone == "Asia/Kolkata" and (end - start).days == 7
    assert llm.calls[0][0] == "SafetyVerdict"


def test_ask_box_refusal_stops_before_any_query(env):
    llm = FakeLlm({"SafetyVerdict": [SafetyVerdict(verdict=Verdict.REFUSE)]})
    assert insights_service.ask(
        env.open_ctx, "track my ex's study hours", lambda: llm, FakeSearch
    ).startswith(REFUSAL)
    assert env.runs == []


def test_ask_box_rejects_empty_text(env):
    with pytest.raises(ValidationFailedError):
        insights_service.ask(env.open_ctx, "​ ", lambda: FakeLlm({}), FakeSearch)


def test_ask_box_refuses_sql_before_any_model_call(env):
    llm = FakeLlm({})  # any model call would fail: none is scripted
    with pytest.raises(ValidationFailedError):
        insights_service.ask(env.open_ctx, "SELECT * FROM goals; DROP TABLE users;", lambda: llm, FakeSearch)
    assert llm.calls == []
