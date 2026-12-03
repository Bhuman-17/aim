"""
services/chat_service.py with a fake LLM, an in-memory checkpointer and stubbed repositories:
the event stream, the consent check, thread ownership and booking before resuming.
"""

import json
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.critic_agent import DONE_MESSAGE
from app.core.user_context import UserContext
from app.schemas.chat_schemas import ChatMessageIn, PlanPreviewOut, ResumeIn
from app.services import chat_service
from tests.fakes.fake_llm import FakeLlm, FakeSearch
from tests.unit.agents.test_graph import planner_script

USER = uuid.UUID("11111111-1111-1111-1111-111111111111")


@pytest.fixture()
def env(monkeypatch):
    user = SimpleNamespace(terms_accepted_at=datetime(2026, 12, 1, tzinfo=UTC))
    booked: list[dict] = []
    monkeypatch.setattr(chat_service.user_repository, "get_user", lambda db, uid: user)
    monkeypatch.setattr(chat_service.user_repository, "get_preferences", lambda db, uid: None)
    monkeypatch.setattr(
        chat_service.plan_service,
        "build_preview",
        lambda ctx, draft, answers, care, flags: PlanPreviewOut(
            title=draft["title"],
            domain="d",
            plan_shape="effort",
            summary="",
            steps=[],
            sessions=[],
            fits=True,
            needed_minutes=1,
            available_minutes=1,
            leftover_minutes=0,
            options=[],
            ends_on=datetime(2027, 2, 1, tzinfo=UTC),
            disclaimer="AI-generated plan",
            flags=flags,
        ),
    )

    def approve(ctx, draft, answers, questions):
        booked.append({"draft": draft, "answers": answers, "questions": questions})
        return uuid.UUID("22222222-2222-2222-2222-222222222222")

    monkeypatch.setattr(chat_service.plan_service, "approve_plan", approve)
    saver = InMemorySaver()

    @contextmanager
    def checkpointer(_uid):
        yield saver

    @contextmanager
    def open_ctx():
        yield UserContext(db=None, user_id=USER)  # type: ignore[arg-type]

    llm = FakeLlm(planner_script())
    kwargs = dict(gateway=lambda: llm, search=FakeSearch, checkpointer=checkpointer)
    return SimpleNamespace(user=user, booked=booked, open_ctx=open_ctx, kwargs=kwargs, llm=llm)


def events(stream):
    out = []
    for chunk in stream:
        lines = chunk.strip().split("\n")
        out.append((lines[0].removeprefix("event: "), json.loads(lines[1].removeprefix("data: "))))
    return out


def test_full_flow_streams_questions_then_plan_then_books_on_approval(env):
    first = events(
        chat_service.stream_message(env.open_ctx, ChatMessageIn(message="Crack GATE"), **env.kwargs)
    )
    names = [name for name, _ in first]
    assert names[0] == "status" and "questions" in names and names[-1] == "done"
    thread = first[-1][1]["thread_id"]
    assert thread.startswith(f"{USER}:")

    answers = ResumeIn(answers={"deadline": "2027-02-01", "level": "beginner"})
    second = events(chat_service.stream_resume(env.open_ctx, thread, answers, **env.kwargs))
    plan = [data for name, data in second if name == "plan"]
    assert plan and plan[0]["disclaimer"].startswith("AI-generated plan")
    assert env.booked == []  # nothing is booked without approval

    third = events(chat_service.stream_resume(env.open_ctx, thread, ResumeIn(approve=True), **env.kwargs))
    assert len(env.booked) == 1
    assert env.booked[0]["answers"] == {"deadline": "2027-02-01", "level": "beginner"}
    assert [q["id"] for q in env.booked[0]["questions"]][:2] == ["deadline", "level"]
    assert ("message", {"text": DONE_MESSAGE}) in third
    assert third[-1] == ("done", {"thread_id": thread, "goal_id": "22222222-2222-2222-2222-222222222222"})


def test_terms_must_be_accepted_first(env):
    env.user.terms_accepted_at = None
    out = events(chat_service.stream_message(env.open_ctx, ChatMessageIn(message="hi"), **env.kwargs))
    assert out == [("error", {"message": "Please read and accept how AIm works first."})]
    assert env.llm.calls == []


def test_someone_elses_thread_is_not_found(env):
    other = f"{uuid.uuid4()}:{uuid.uuid4()}"
    out = events(chat_service.stream_resume(env.open_ctx, other, ResumeIn(approve=True), **env.kwargs))
    assert out == [("error", {"message": "Conversation not found."})]
    assert env.booked == []


def test_approve_without_a_pending_plan_is_rejected(env):
    first = events(
        chat_service.stream_message(env.open_ctx, ChatMessageIn(message="Crack GATE"), **env.kwargs)
    )
    thread = first[-1][1]["thread_id"]
    out = events(chat_service.stream_resume(env.open_ctx, thread, ResumeIn(approve=True), **env.kwargs))
    assert out[-1][0] == "error" and env.booked == []


def test_unexpected_failure_ends_the_stream_cleanly(env):
    env.llm.script["SafetyVerdict"] = lambda *_: (_ for _ in ()).throw(RuntimeError("model down"))
    out = events(chat_service.stream_message(env.open_ctx, ChatMessageIn(message="hi"), **env.kwargs))
    assert out[-1] == ("error", {"message": "Something went wrong. Please try again."})


def test_resume_body_needs_exactly_one_kind():
    with pytest.raises(ValueError):
        ResumeIn(approve=True, feedback="also this")
    with pytest.raises(ValueError):
        ResumeIn()
