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
from app.agents.llm import ModerationResult
from app.agents.schemas import (
    CriticOutput,
    Intent,
    NotesAnswer,
    RefuseCategory,
    RouterDecision,
    SafetyVerdict,
    Verdict,
)
from app.core.disclaimers import REFUSAL
from app.core.user_context import UserContext
from app.schemas.chat_schemas import ChatMessageIn, PlanPreviewOut, ResumeIn
from app.services import chat_service
from tests.fakes.fake_llm import FakeLlm, FakeNotes, FakePassage, FakeSearch
from tests.unit.agents.test_graph import STEPS, planner_script

USER = uuid.UUID("11111111-1111-1111-1111-111111111111")


def _fake_chat_tables(monkeypatch):
    """chats / chat_items (migration 0016) in memory: thread_id -> SimpleNamespace(chat, items)."""
    repo = chat_service.chat_history_service.chat_repository
    store: dict[str, SimpleNamespace] = {}

    def create_chat(db, thread_id, user_id, title, now):
        chat = SimpleNamespace(
            thread_id=thread_id,
            user_id=user_id,
            title=title,
            title_source="auto",
            goal_id=None,
            created_at=now,
            updated_at=now,
            items=[],
        )
        store[thread_id] = chat
        return chat

    def add_items(db, chat, items, now):
        chat.items.extend(SimpleNamespace(kind=k, payload=p, created_at=now) for k, p in items)
        chat.updated_at = now

    monkeypatch.setattr(repo, "get_chat", lambda db, thread_id: store.get(thread_id))
    monkeypatch.setattr(repo, "create_chat", create_chat)
    monkeypatch.setattr(repo, "add_items", add_items)
    monkeypatch.setattr(
        repo, "items", lambda db, thread_id: store[thread_id].items if thread_id in store else []
    )
    monkeypatch.setattr(repo, "delete_chat", lambda db, thread_id: store.pop(thread_id, None) is not None)
    return store


@pytest.fixture()
def env(monkeypatch):
    user = SimpleNamespace(terms_accepted_at=datetime(2026, 12, 1, tzinfo=UTC), display_name="Asha Rao")
    booked: list[dict] = []
    monkeypatch.setattr(chat_service.user_repository, "get_user", lambda db, uid: user)
    monkeypatch.setattr(chat_service.user_repository, "get_preferences", lambda db, uid: None)
    monkeypatch.setattr(chat_service.goal_repository, "list_goals", lambda db: [])
    monkeypatch.setattr(chat_service.memory_service.fact_repository, "list_facts", lambda db: [])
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
    chats = _fake_chat_tables(monkeypatch)
    saver = InMemorySaver()

    @contextmanager
    def checkpointer(_uid):
        yield saver

    open_transactions = [0]

    @contextmanager
    def open_ctx():
        open_transactions[0] += 1
        try:
            yield UserContext(db=None, user_id=USER)  # type: ignore[arg-type]
        finally:
            open_transactions[0] -= 1

    llm = FakeLlm(planner_script())
    open_during_model_calls: list[int] = []
    scripted = llm.structured

    def structured(*args, **kwargs):
        open_during_model_calls.append(open_transactions[0])
        return scripted(*args, **kwargs)

    llm.structured = structured  # type: ignore[method-assign]
    kwargs = dict(gateway=lambda: llm, search=FakeSearch, checkpointer=checkpointer)
    return SimpleNamespace(
        user=user,
        booked=booked,
        open_ctx=open_ctx,
        kwargs=kwargs,
        llm=llm,
        saver=saver,
        open_during_model_calls=open_during_model_calls,
        chats=chats,
    )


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


def test_no_database_transaction_is_open_while_the_model_runs(env):
    first = events(
        chat_service.stream_message(env.open_ctx, ChatMessageIn(message="Crack GATE"), **env.kwargs)
    )
    thread = first[-1][1]["thread_id"]
    answers = ResumeIn(answers={"deadline": "2027-02-01", "level": "beginner"})
    events(chat_service.stream_resume(env.open_ctx, thread, answers, **env.kwargs))
    assert env.open_during_model_calls, "the model was never called"
    assert set(env.open_during_model_calls) == {0}


def _history(env, thread):
    @contextmanager
    def saver(_uid):
        yield env.saver

    return chat_service.get_history(UserContext(db=None, user_id=USER), thread, checkpointer=saver)  # type: ignore[arg-type]


def test_history_after_a_refresh_shows_messages_and_pending_questions_then_the_plan(env):
    first = events(
        chat_service.stream_message(env.open_ctx, ChatMessageIn(message="Crack GATE"), **env.kwargs)
    )
    thread = first[-1][1]["thread_id"]
    history = _history(env, thread)
    assert history.lines[0].role == "user" and history.lines[0].text == "Crack GATE"
    assert [q["id"] for q in history.questions or []][:2] == ["deadline", "level"]
    assert history.plan is None

    answers = ResumeIn(answers={"deadline": "2027-02-01", "level": "beginner"})
    events(chat_service.stream_resume(env.open_ctx, thread, answers, **env.kwargs))
    history = _history(env, thread)
    assert history.questions is None
    assert history.plan is not None and history.plan.disclaimer.startswith("AI-generated plan")
    calls_before = len(env.llm.calls)
    _history(env, thread)
    assert len(env.llm.calls) == calls_before


def test_the_transcript_keeps_questions_answers_and_the_plan_in_order_with_a_title(env):
    first = events(
        chat_service.stream_message(env.open_ctx, ChatMessageIn(message="Crack GATE"), **env.kwargs)
    )
    thread = first[-1][1]["thread_id"]
    answers = ResumeIn(answers={"deadline": "2027-02-01", "level": "beginner"})
    events(chat_service.stream_resume(env.open_ctx, thread, answers, **env.kwargs))

    history = _history(env, thread)
    kinds = [i.kind for i in history.items]
    assert kinds[0] == "user" and history.items[0].payload["text"] == "Crack GATE"
    assert kinds.index("questions") < kinds.index("answers") < kinds.index("plan")
    picked = next(i for i in history.items if i.kind == "answers").payload["answers"]
    assert picked == {"deadline": "2027-02-01", "level": "beginner"}
    # the title follows the plan, with the deadline the user gave (not a date from the model)
    assert history.title is not None and history.title.endswith(", by 1 Feb") and len(history.title) <= 40

    events(chat_service.stream_resume(env.open_ctx, thread, ResumeIn(approve=True), **env.kwargs))
    booked = _history(env, thread).items[-1]
    assert booked.kind in ("booked", "assistant")
    assert env.chats[thread].goal_id == uuid.UUID("22222222-2222-2222-2222-222222222222")


def test_deleting_a_chat_removes_its_transcript_and_checkpoints(env):
    first = events(
        chat_service.stream_message(env.open_ctx, ChatMessageIn(message="Crack GATE"), **env.kwargs)
    )
    thread = first[-1][1]["thread_id"]

    @contextmanager
    def saver(_uid):
        yield env.saver

    chat_service.delete_chat(UserContext(db=None, user_id=USER), thread, checkpointer=saver)  # type: ignore[arg-type]
    assert thread not in env.chats
    with pytest.raises(chat_service.NotFoundError):
        _history(env, thread)
    with pytest.raises(chat_service.NotFoundError):
        chat_service.delete_chat(UserContext(db=None, user_id=USER), thread, checkpointer=saver)  # type: ignore[arg-type]


def test_history_of_someone_elses_or_an_unknown_thread_is_not_found(env):
    with pytest.raises(chat_service.NotFoundError):
        _history(env, f"{uuid.uuid4()}:{uuid.uuid4()}")
    with pytest.raises(chat_service.NotFoundError):
        _history(env, f"{USER}:{uuid.uuid4()}")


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


def test_attached_notes_reach_the_notes_agent_and_the_reply_cites_the_page(env):
    doc = uuid.uuid4()
    notes = FakeNotes([FakePassage(str(doc), "Biology notes", 3, "Osmosis moves water across a membrane.")])
    env.llm.script["RouterDecision"] = [RouterDecision(intent=Intent.NOTES_QUESTION)]
    env.llm.script["NotesAnswer"] = [NotesAnswer(text="Water moves across a membrane [1].", found=True)]
    body = ChatMessageIn(message="Explain osmosis from my notes", document_ids=[doc])
    out = events(chat_service.stream_message(env.open_ctx, body, **env.kwargs, notes=lambda _open: notes))
    assert ("message", {"text": "Water moves across a membrane [p. 3]."}) in out
    assert ("status", {"step": "Reading your notes"}) in out
    assert notes.calls == [("Explain osmosis from my notes", [str(doc)])]
    assert env.open_during_model_calls and max(env.open_during_model_calls) == 0


def test_at_most_five_notes_can_be_attached():
    with pytest.raises(ValueError):
        ChatMessageIn(message="hi", document_ids=[uuid.uuid4() for _ in range(6)])


def test_messages_are_cleaned_before_the_gate_and_blank_ones_refused(env):
    seen = []
    scripted = env.llm.script["SafetyVerdict"]
    env.llm.script["SafetyVerdict"] = lambda system, messages: (
        seen.append(messages[-1].content) or scripted[0]
    )
    events(chat_service.stream_message(env.open_ctx, ChatMessageIn(message="ｃｒａｃｋ​ GATE"), **env.kwargs))
    assert seen[0] == "crack GATE"
    out = events(chat_service.stream_message(env.open_ctx, ChatMessageIn(message="​​"), **env.kwargs))
    assert out == [("error", {"message": "Please type a message."})]


def test_a_refused_message_reaches_the_review_queue_as_its_category_only(env, monkeypatch):
    logged = []
    monkeypatch.setattr(
        chat_service.review_service, "log_refusal", lambda ctx, category: logged.append(category)
    )
    env.llm.script["SafetyVerdict"] = [
        SafetyVerdict(verdict=Verdict.REFUSE, refuse_category=RefuseCategory.EXAM_CHEATING)
    ]
    body = ChatMessageIn(message="Plan how to sneak notes into my GATE exam")
    out = events(chat_service.stream_message(env.open_ctx, body, **env.kwargs, notes=lambda _open: None))
    assert any(kind == "message" and data["text"].startswith(REFUSAL) for kind, data in out)
    assert logged == ["exam_cheating"]


def test_the_fix_up_pass_says_what_it_is_doing():
    from app.services.chat_service import fixing_label

    assert fixing_label("Step 2 has no source.\nStep 4 is too big.\n") == (
        "Improving the plan: fixing 2 things the check found"
    )
    assert fixing_label("") == "Improving the plan: fixing what the check found"


def _to_plan(env):
    first = events(
        chat_service.stream_message(env.open_ctx, ChatMessageIn(message="Crack GATE"), **env.kwargs)
    )
    thread = first[-1][1]["thread_id"]
    answers = ResumeIn(answers={"deadline": "2027-02-01", "level": "beginner"})
    return thread, events(chat_service.stream_resume(env.open_ctx, thread, answers, **env.kwargs))


def test_the_plan_shows_while_the_critic_checks_it_then_the_checked_plan_follows(env):
    """Decision 3 (11 Dec 2026): a usable plan as soon as the Planner finishes."""
    thread, second = _to_plan(env)
    plans = [data for name, data in second if name == "plan"]
    assert [p["checking"] for p in plans] == [True, False]
    assert plans[1]["improved"] is False
    names = [name for name, _ in second]
    assert names.index("plan") < names.index("status", names.index("plan"))  # "Checking sources and safety"
    assert ("status", {"step": chat_service.CHECKING_LABEL}) in second
    kept = [i.kind for i in env.chats[thread].items]
    assert kept.count("plan") == 1  # only the checked plan stays in the transcript


def test_a_plan_moderation_flags_waits_for_the_critic(env):
    env.llm.moderation = lambda text: ModerationResult(flagged="Cover my tracks" in text)
    env.llm.script["CurriculumOutput"] = [STEPS.model_copy(update={"title": "Cover my tracks"})]
    _, second = _to_plan(env)
    assert [p["checking"] for name, p in second if name == "plan"] == [False]


def test_after_a_fix_up_pass_the_plan_says_improved(env):
    fix = CriticOutput(
        approved=False, unsafe=False, must_revise=True, issues=["Step 2 is wrong"], failing_steps=[2]
    )
    env.llm.script["CriticOutput"] = [fix, CriticOutput(approved=True, unsafe=False)]
    _, second = _to_plan(env)
    plans = [data for name, data in second if name == "plan"]
    assert [p["checking"] for p in plans] == [True, False] and plans[-1]["improved"] is True


def test_an_early_plan_with_an_unsafe_step_is_withdrawn_before_the_rewrite(env):
    unsafe = CriticOutput(approved=False, unsafe=True, issues=["crash diet"], failing_steps=[2])
    env.llm.script["CriticOutput"] = [unsafe, CriticOutput(approved=True, unsafe=False)]
    _, second = _to_plan(env)
    names = [name for name, _ in second]
    early = names.index("plan")
    assert early < names.index("plan_withdrawn") < names.index("plan", early + 1)


def test_picked_up_chips_use_proper_case():
    # day run 12 Dec, item 7: "Here's what I picked up" read "bangalore", "luxury, wi-fi"
    from app.services.chat_service import picked_up

    chips = picked_up({"destination": "bangalore", "amenities": "luxury, wi-fi", "start_date": "2026-12-23"})
    assert [c["value"] for c in chips] == ["Bangalore", "Luxury, Wi-Fi", "Wed 23 Dec 2026"]


def test_a_one_letter_or_initial_name_is_not_used_as_a_first_name():
    from app.services.chat_service import usable_first_name

    assert usable_first_name("Asha Rao") == "Asha"
    assert usable_first_name("A") == "" and usable_first_name("A. Rao") == ""
    assert usable_first_name("  ") == "" and usable_first_name("Jo") == "Jo"
