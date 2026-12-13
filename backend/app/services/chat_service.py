"""
chat_service.py — Runs the planning conversation and streams what happens as server-sent events.

Called by: api/routes/chat_routes.py (POST /chat, POST /chat/{thread_id}/resume, GET /chat/{thread_id})
Calls:     agents/graph.py, agents/llm.py, core/usage_limit.py (cost guard), integrations/web_search.py,
           services/plan_service.py,
           db/checkpointer.py, repositories/user_repository.py, services/document_service.py
           (NotesSearcher: the agents read the user's notes through it, one short transaction each),
           services/insights_service.py (InsightsRunner: allow-listed progress queries),
           guardrails/input_guard.py (every message, answer and change request is cleaned first),
           services/memory_service.py (saved facts for the agents; learning after each reply),
           services/replan_service.py (ChatReplanner: "clear my day", "I missed two days"),
           integrations/link_check.py (dead search links are dropped before a plan shows them)
Tested in: tests/unit/services/test_chat_service.py (fake LLM, in-memory checkpointer)

One request = one run of the graph until it ends or pauses:
  * a new message starts at the Safety Gate;
  * a resume answers the questions, approves the plan or asks for a change.
The first "status" event is sent before any work starts, so the user sees progress at once.
After a new message has been answered (and only when the Safety Gate allowed it), the Memory
Keeper reads that message for lasting facts (services/memory_service.py), after "done".
No database transaction stays open while a model runs: the checks use a short transaction, the
graph writes checkpoints over its own autocommit connection, and the plan preview opens another
short transaction. On approval the plan is booked here (plan_service.approve_plan) in its OWN
transaction, committed BEFORE the graph is resumed, so a cut-off stream can't leave a "Done!"
without the booking.

Events (each is "event: <name>" + one JSON "data:" line):
  status    {"step": "Checking your request"}     progress while agents work
  message   {"text": "..."}                       an assistant reply
  questions {"questions": [...], "round": n,       tap-option questions (resume with answers); "assumed"
             "assumed": [...], "optional": bool}   chips may be edited, "optional" extras may be skipped
  plan      {PlanPreviewOut}                      the preview card (resume with approve/feedback)
  picked_up {"facts": [{"key", "value"}]}        what AIm understood from the user's words
  plan_change {PlanChangeOut}                    a re-plan from chat (Approve / Reject / Undo card)
  done      {"thread_id": "...", "goal_id": ...}  the run finished or paused
  error     {"message": "..."}                    something failed; nothing was booked
The user must have accepted the consent screen before any of this runs.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any, cast

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command

from app.agents.common import AgentDeps, NotesSearch
from app.agents.graph import build_graph
from app.agents.llm import LlmGateway, MeteredGateway, OpenAIGateway
from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError, UsageLimitError, ValidationFailedError
from app.core.usage_limit import get_budget
from app.core.user_context import UserContext
from app.db.checkpointer import user_checkpointer
from app.guardrails.input_guard import InputRejectedError, clean_message
from app.integrations.link_check import LinkChecker
from app.integrations.web_search import WebSearch, build_web_search
from app.repositories import goal_repository, user_repository
from app.schemas.chat_schemas import ChatHistoryOut, ChatLineOut, ChatMessageIn, ResumeIn
from app.schemas.event_schemas import EventCreate
from app.services import (
    calendar_service,
    chat_history_service,
    document_service,
    goal_edit_service,
    insights_service,
    memory_service,
    plan_service,
    replan_service,
    review_service,
)
from app.skills import busy_time
from app.skills.fact_display import proper_value
from app.skills.trace_mask import mask_for_tracing
from app.skills.typed_answers import EVENING_HOUR

logger = logging.getLogger(__name__)

MAX_PICKED_UP = 8
NODE_LABELS = {
    "safety_gate": "Checking your request",
    "safety_recheck": "Checking your answers",
    "router": "Understanding your message",
    "clarifier": "Thinking of questions",
    "research": "Finding good sources",
    "curriculum": "Building your plan",
    "critic": "Double-checking the plan",
    "notes": "Reading your notes",
    "insights": "Looking at your progress",
    "file_progress": "Reading your files and your progress",
    "replan": "Finding new times",
}

# While the early plan is on screen and the Critic checks it.
CHECKING_LABEL = "Checking sources and safety (you can read the plan)"

OpenContext = Callable[[], AbstractContextManager[UserContext]]
Checkpointer = Callable[[uuid.UUID], AbstractContextManager[BaseCheckpointSaver[Any]]]
NotesFactory = Callable[[OpenContext], NotesSearch]


def default_notes(open_ctx: OpenContext) -> NotesSearch:
    return document_service.NotesSearcher(open_ctx)


def langfuse_mask(app_env: str) -> Callable[..., Any] | None:
    """Full text in traces only in development (for evals); everywhere else no emails, phones, names or
    long user text (skills/trace_mask.py, decision of 11 Dec 2026)."""
    return None if app_env == "development" else mask_for_tracing


@lru_cache
def _langfuse_ready() -> bool:
    settings = get_settings()
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return False
    from langfuse import Langfuse

    Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        base_url=settings.langfuse_base_url,
        environment=settings.app_env,
        mask=langfuse_mask(settings.app_env),
    )
    return True


def default_gateway() -> LlmGateway:
    settings = get_settings()
    callbacks: list[Any] = []
    if _langfuse_ready():
        from langfuse.langchain import CallbackHandler

        callbacks.append(CallbackHandler(public_key=settings.langfuse_public_key))
    return OpenAIGateway(settings, callbacks)


@lru_cache
def default_search() -> WebSearch:
    return build_web_search(get_settings())


@lru_cache
def default_links() -> LinkChecker | None:
    """Checks search links before a plan shows them; only when web search is on (tests: off)."""
    return LinkChecker() if get_settings().web_search_ready else None


def sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


def stream_message(
    open_ctx: OpenContext,
    body: ChatMessageIn,
    gateway: Callable[[], LlmGateway] = default_gateway,
    search: Callable[[], WebSearch] = default_search,
    checkpointer: Checkpointer = user_checkpointer,
    notes: NotesFactory = default_notes,
) -> Iterator[str]:
    attached = [str(i) for i in body.document_ids]
    yield from _run(
        open_ctx,
        body.thread_id,
        None,
        body.message,
        gateway,
        search,
        checkpointer,
        notes,
        attached,
        body.ask_files,
    )


def stream_resume(
    open_ctx: OpenContext,
    thread_id: str,
    body: ResumeIn,
    gateway: Callable[[], LlmGateway] = default_gateway,
    search: Callable[[], WebSearch] = default_search,
    checkpointer: Checkpointer = user_checkpointer,
    notes: NotesFactory = default_notes,
) -> Iterator[str]:
    yield from _run(open_ctx, thread_id, body, None, gateway, search, checkpointer, notes)


def _run(
    open_ctx: OpenContext,
    thread_id: str | None,
    resume: ResumeIn | None,
    message: str | None,
    gateway: Callable[[], LlmGateway],
    search: Callable[[], WebSearch],
    checkpointer: Checkpointer,
    notes: NotesFactory,
    document_ids: list[str] | None = None,
    ask_files: bool = False,
) -> Iterator[str]:
    try:
        goal_id: str | None = None
        booked: dict[str, Any] = {}
        turn = chat_history_service.Turn()
        if resume is not None and resume.approve:
            goal_id = _book_approved_plan(open_ctx, thread_id or "", checkpointer)  # committed first
            turn.goal_id = goal_id
            turn.add("booked", {"goal_id": goal_id})
            try:  # the numbers for the "Done!" reply; the plan is already booked either way
                with open_ctx() as ctx:
                    booked = plan_service.booked_summary(ctx, uuid.UUID(goal_id))
            except Exception as error:  # noqa: BLE001 - the plain "Done!" line instead of a broken chat
                logger.warning("Booked-plan summary failed (%s)", type(error).__name__)
        # A short transaction for the checks; it is closed again BEFORE any model call, so no
        # database transaction (and pooled connection) is held while the model thinks.
        with open_ctx() as ctx:
            _require_terms(ctx)
            thread = _own_thread(ctx, thread_id)
            user_id = ctx.user_id
            budget = get_budget()
            budget.check(user_id)  # used up already? say so before any work starts
            memory = memory_service.known_facts(ctx)
            deps = AgentDeps(
                llm=MeteredGateway(gateway(), budget, user_id),
                search=search(),
                today=ctx.now().date(),
                evening=ctx.now().hour >= EVENING_HOUR,
                preferences_note=_prefs(ctx),
                profile_note=profile_note(ctx, memory),
                memory=memory,
                notes=notes(open_ctx),
                insights=insights_service.InsightsRunner(open_ctx),
                replanner=ChatReplanner(open_ctx),
                links=default_links(),
                first_name=_first_name(ctx),
            )
        # The checkpointer has its own autocommit connection: each checkpoint is written at once.
        text = clean_message(message or "") if resume is None else ""  # a refused message stops here
        if resume is None:
            turn.first_message = text
            turn.add("user", {"text": text})
        elif resume.answers is not None:
            turn.add("answers", {"answers": {k: clean_message(v) for k, v in resume.answers.items()}})
        elif not resume.approve and resume.feedback:
            turn.add("user", {"text": clean_message(resume.feedback), "change_request": True})
        # the checks passed: show progress at once, before the first model call
        yield sse(
            "status", {"step": "Reading your message" if resume is None else "Picking up where we left off"}
        )
        with checkpointer(user_id) as saver:
            graph = build_graph(saver)
            config: dict[str, Any] = {"configurable": {"thread_id": thread, "deps": deps}}
            if resume is None:
                graph_input: Any = {
                    "messages": [HumanMessage(text)],
                    "document_ids": document_ids or [],
                    "ask_files": ask_files,
                }
            elif goal_id is not None:
                graph_input = Command(resume={"approved": True, "goal_id": goal_id, "booked": booked})
            else:
                graph_input = _resume_command(graph, config, resume)
            for event, data in _stream(open_ctx, graph, graph_input, config):
                _keep(turn, event, data)
                yield sse(event, data)
            values = graph.get_state(cast(RunnableConfig, config)).values
            user_text = " ".join(
                str(m.content) for m in values.get("messages", []) if isinstance(m, HumanMessage)
            )
            facts = {**(values.get("answers") or {}), **(values.get("extracted") or {})}  # the user's own
            chat_history_service.record(open_ctx, thread, turn, facts, user_text)
            yield sse("done", {"thread_id": thread, "goal_id": goal_id})
            if resume is None and _allowed(graph, config):
                memory_service.remember(open_ctx, deps.llm, text)
            elif resume is None:
                _queue_refusal(open_ctx, graph, config)
    except (ForbiddenError, NotFoundError, ValidationFailedError) as error:
        yield sse("error", {"message": error.message})
    except InputRejectedError as error:
        yield sse("error", {"message": str(error)})
    except UsageLimitError as error:  # the cost guard: a calm reply in the chat, not an error
        yield sse("message", {"text": error.message})
    except Exception as error:  # noqa: BLE001 - the stream must end cleanly; details go to the log
        logger.exception("Chat run failed: %s", type(error).__name__)
        yield sse("error", {"message": "Something went wrong. Please try again."})


def get_history(
    ctx: UserContext, thread_id: str, checkpointer: Checkpointer = user_checkpointer
) -> ChatHistoryOut:
    """The conversation so far, so the chat can be shown again after a page refresh.

    Returns the user's and AIm's messages plus whatever AIm is waiting for (questions or the plan
    preview, rebuilt against the calendar as it is now). Makes no model call.
    """
    _require_terms(ctx)
    thread = _own_thread(ctx, thread_id)
    with checkpointer(ctx.user_id) as saver:
        config: RunnableConfig = {"configurable": {"thread_id": thread}}
        snapshot = build_graph(saver).get_state(config)
        if not snapshot.values:
            raise NotFoundError("Conversation")
        values = snapshot.values
        pending = next((p.value for task in snapshot.tasks for p in task.interrupts), None)
    lines = [
        ChatLineOut(role="user" if isinstance(m, HumanMessage) else "assistant", text=str(m.content))
        for m in values.get("messages", [])
        if isinstance(m, HumanMessage | AIMessage) and str(m.content).strip()
    ]
    history = ChatHistoryOut(
        thread_id=thread,
        lines=lines,
        goal_id=values.get("goal_id"),
        picked_up=picked_up(values.get("extracted") or {}),
        title=chat_history_service.get_title(ctx, thread),
        items=chat_history_service.transcript(ctx, thread),
    )
    if pending and pending.get("type") == "questions":
        history.questions = pending["questions"]
        history.round = pending.get("round", 0)
        history.assumed = pending.get("assumed", [])
        history.optional = bool(pending.get("optional"))
    elif pending and pending.get("type") == "plan":
        answers, care, flags = values.get("answers", {}), pending.get("care_area"), pending.get("flags", [])
        history.plan = plan_service.build_preview(ctx, pending["draft"], answers, care, flags)
    return history


def delete_chat(ctx: UserContext, thread_id: str, checkpointer: Checkpointer = user_checkpointer) -> None:
    """Delete a conversation: its title and transcript, and the graph's checkpoints (all under RLS)."""
    thread = _own_thread(ctx, thread_id)
    found = chat_history_service.delete(ctx, thread)
    with checkpointer(ctx.user_id) as saver:
        config: RunnableConfig = {"configurable": {"thread_id": thread}}
        had_state = bool(build_graph(saver).get_state(config).values)
        saver.delete_thread(thread)
    if not (found or had_state):
        raise NotFoundError("Conversation")


def _book_approved_plan(open_ctx: OpenContext, thread_id: str, checkpointer: Checkpointer) -> str:
    """Book the plan in its own transaction, so it is saved even if the stream is cut off afterwards."""
    with open_ctx() as ctx:
        _require_terms(ctx)
        thread = _own_thread(ctx, thread_id)
        with checkpointer(ctx.user_id) as saver:
            config: dict[str, Any] = {"configurable": {"thread_id": thread}}
            pending, values = _pending_interrupt(build_graph(saver), config)
            if pending.get("type") != "plan":
                raise ValidationFailedError("The conversation isn't waiting for a plan decision.")
            booked = values.get("goal_id")
            if booked:  # this chat's plan is already booked: the new plan changes it (undo on the Goal page)
                revision = goal_edit_service.propose_from_draft(
                    ctx, uuid.UUID(str(booked)), pending["draft"], _deadline_day(values.get("answers", {}))
                )
                goal_edit_service.approve(ctx, revision.id)
                return str(booked)
            goal_id = plan_service.approve_plan(
                ctx, pending["draft"], values.get("answers", {}), values.get("questions_asked", [])
            )
    return str(goal_id)


def _deadline_day(answers: dict[str, Any]) -> date | None:
    """The deadline the user answered, if it is a plain date (a changed answer moves the booked plan)."""
    try:
        return date.fromisoformat(str(answers.get("deadline", ""))[:10])
    except ValueError:
        return None


def _require_terms(ctx: UserContext) -> None:
    user = user_repository.get_user(ctx.db, ctx.user_id)
    if user is None or user.terms_accepted_at is None:
        raise ForbiddenError("Please read and accept how AIm works first.")


def _own_thread(ctx: UserContext, thread_id: str | None) -> str:
    """Thread ids are '<user_id>:<uuid>'; row-level security enforces the same rule in the database."""
    if thread_id is None:
        return f"{ctx.user_id}:{uuid.uuid4()}"
    owner, _, rest = thread_id.partition(":")
    if owner != str(ctx.user_id) or not rest:
        raise NotFoundError("Conversation")
    return thread_id


def _prefs(ctx: UserContext) -> str:
    p = user_repository.get_preferences(ctx.db, ctx.user_id)
    if p is None:
        return "no preferences saved yet"
    days = ", ".join("Mon Tue Wed Thu Fri Sat Sun".split()[d] for d in sorted(p.work_weekdays))
    return (
        f"free time between {p.day_start:%H:%M} and {p.day_end:%H:%M} on {days}; "
        f"focus level {p.focus_level}; "
        f"up to {p.max_sessions_per_day} sessions a day"
    )


def profile_note(ctx: UserContext, memory: dict[str, str] | None = None) -> str:
    """What the agents may know about the user: saved facts and active goals (titles and dates only)."""
    parts = [memory_service.facts_note(memory or {})]
    goals = [g for g in goal_repository.list_goals(ctx.db) if g.status in ("planned", "active", "draft")][:8]
    if goals:
        parts.append("Active goals: " + "; ".join(f"{g.title} (by {g.deadline:%Y-%m-%d})" for g in goals))
    return "\n".join(p for p in parts if p)


def _first_name(ctx: UserContext) -> str:
    """What the user asked to be called, first word only (the voice uses it now and then)."""
    user = user_repository.get_user(ctx.db, ctx.user_id)
    return usable_first_name(user.display_name if user else None)


def usable_first_name(display_name: str | None) -> str:
    """The first word, unless it's only an initial ("A", "A."): AIm doesn't call anyone "A"."""
    words = (display_name or "").split()
    first = words[0].rstrip(".")[:40] if words else ""
    return first if len(first) >= 2 else ""


def picked_up(extracted: dict[str, Any]) -> list[dict[str, str]]:
    """The facts AIm took from the user's words (the "Here's what I picked up" chips)."""
    return [
        {"key": str(k), "value": proper_value(v)}  # "bangalore" -> "Bangalore" (skills/fact_display.py)
        for k, v in list(extracted.items())[:MAX_PICKED_UP]
        if str(v).strip()
    ]


def _queue_refusal(open_ctx: OpenContext, graph: Any, config: dict[str, Any]) -> None:
    """A refused message goes to the reviewers' queue as its category only (no text, no user)."""
    values = graph.get_state(config).values
    if values.get("verdict") == "refuse":
        with open_ctx() as ctx:
            review_service.log_refusal(ctx, values.get("refuse_category"))


def _allowed(graph: Any, config: dict[str, Any]) -> bool:
    """Only messages the Safety Gate let through are read for facts."""
    verdict = graph.get_state(config).values.get("verdict")
    return verdict in ("allow", "allow_with_care")


def _pending_interrupt(graph: Any, config: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    snapshot = graph.get_state(config)
    for task in snapshot.tasks:
        for pending in task.interrupts:
            return pending.value, snapshot.values
    raise ValidationFailedError("There is nothing waiting for an answer in this conversation.")


def _resume_command(graph: Any, config: dict[str, Any], resume: ResumeIn) -> Command[Any]:
    pending, _ = _pending_interrupt(graph, config)
    if resume.answers is not None:
        if pending.get("type") not in ("questions", "plan"):  # at the plan: "Change my answers"
            raise ValidationFailedError("The conversation isn't waiting for answers.")
        return Command(resume={"answers": {k: clean_message(v) for k, v in resume.answers.items()}})
    if pending.get("type") != "plan":
        raise ValidationFailedError("The conversation isn't waiting for a plan decision.")
    return Command(resume={"approved": False, "feedback": clean_message(resume.feedback or "")})


# What the transcript keeps of each streamed event (status lines are not kept).
TRANSCRIPT_KIND = {
    "message": "assistant",
    "questions": "questions",
    "plan": "plan",
    "plan_change": "plan_change",
    "picked_up": "picked_up",
}


def _keep(turn: chat_history_service.Turn, event: str, data: dict[str, Any]) -> None:
    kind = TRANSCRIPT_KIND.get(event)
    if kind is None or (event == "plan" and data.get("checking")):
        return  # the early plan is replaced by the checked one; only that one is kept
    turn.add(kind, data)
    if event == "plan":
        turn.plan_title = str(data.get("title") or "") or None


Event = tuple[str, dict[str, Any]]


def fixing_label(note: str) -> str:
    """The progress line while the plan's one fix-up pass runs (it can take 20-30 s: say why)."""
    count = len([line for line in note.splitlines() if line.strip()])
    if count <= 1:
        return "Improving the plan: fixing what the check found"
    return f"Improving the plan: fixing {count} things the check found"


def _stream(open_ctx: OpenContext, graph: Any, graph_input: Any, config: dict[str, Any]) -> Iterator[Event]:
    started = time.monotonic()
    for chunk in graph.stream(graph_input, config, stream_mode="updates"):
        for node, update in chunk.items():
            # step names and seconds only (no content): where a slow plan spends its time; Langfuse has
            # the same steps as spans when tracing is on
            logger.info("graph step %s done at %.1f s", node, time.monotonic() - started)
            if node == "__interrupt__":
                for pending in update:
                    yield _interrupt_event(open_ctx, graph, config, pending.value)
                continue
            if node == "early_screen" and (update or {}).get("early_preview"):
                yield _plan_event(open_ctx, graph, config, checking=True)
                yield "status", {"step": CHECKING_LABEL}
                continue
            if node == "critic" and (update or {}).get("phase") == "revise":
                if update.get("hide_preview"):
                    yield "plan_withdrawn", {}  # a flagged step never stays on screen while it is rewritten
                yield "status", {"step": fixing_label((update or {}).get("revision_note", ""))}
            elif node in NODE_LABELS:
                yield "status", {"step": NODE_LABELS[node]}
            if node == "clarifier" and (update or {}).get("extracted"):
                yield "picked_up", {"facts": picked_up(update["extracted"])}
            for msg in (update or {}).get("messages", []):
                if isinstance(msg, AIMessage):
                    yield "message", {"text": str(msg.content)}
            if node in ("replan", "busy") and (update or {}).get("plan_change"):
                yield "plan_change", update["plan_change"]


class ChatReplanner:
    """What the replan agent uses (agents/common.py ChatReplanner): one short transaction each,
    committed, so the proposal is there when the user taps Approve."""

    def __init__(self, open_ctx: OpenContext) -> None:
        self._open_ctx = open_ctx

    def clear_today(self) -> dict[str, Any] | None:
        with self._open_ctx() as ctx:
            change = replan_service.clear_today(ctx)
            return change.model_dump(mode="json") if change else None

    def clear_days(self, first: str, last: str, only: list[str] | None = None) -> dict[str, Any] | None:
        with self._open_ctx() as ctx:
            change = replan_service.clear_days(
                ctx,
                date.fromisoformat(first),
                date.fromisoformat(last),
                only=[date.fromisoformat(d) for d in only or []],
            )
            return change.model_dump(mode="json") if change else None

    def respread_missed(self) -> dict[str, Any] | None:
        with self._open_ctx() as ctx:
            change = replan_service.respread_missed(ctx)
            return change.model_dump(mode="json") if change else None

    def busy_on(self, day: str) -> list[tuple[str, str, str]]:
        """Events (not sessions: those move) on the day, in the user's clock, cut to that day."""
        with self._open_ctx() as ctx:
            on = date.fromisoformat(day)
            start = datetime.combine(on, datetime.min.time(), tzinfo=ctx.tz)
            end = start + timedelta(days=1)
            out = []
            for item in calendar_service.list_calendar(ctx, start, end):
                if item.item_type != "event":
                    continue
                begin = max(item.starts_at.astimezone(ctx.tz), start)
                finish = min(item.ends_at.astimezone(ctx.tz), end - timedelta(minutes=1))
                out.append((item.title, f"{begin:%H:%M}", f"{finish:%H:%M}"))
            return out

    def add_busy(self, title: str, day: str, start: str, end: str, all_day: bool) -> dict[str, Any]:
        """A busy time told in the chat: checked (skills/busy_time.py), added like the Calendar's Quick
        event, and clashing sessions re-planned (proposed with approval mode "ask")."""
        with self._open_ctx() as ctx:
            on, begin, finish = busy_time.check(day, start, end, all_day, ctx.now().date())
            starts = datetime.combine(on, begin, tzinfo=ctx.tz)
            ends = datetime.combine(on, finish, tzinfo=ctx.tz)
            created = calendar_service.add_event(
                ctx,
                EventCreate(title=(title or "Busy").strip()[:80] or "Busy", starts_at=starts, ends_at=ends),
            )
            out = created.model_dump(mode="json")
            # the reply quotes these times: the user's clock, not UTC (user test T4)
            out["event"]["starts_at"] = created.event.starts_at.astimezone(ctx.tz).isoformat()
            out["event"]["ends_at"] = created.event.ends_at.astimezone(ctx.tz).isoformat()
            return out


def _interrupt_event(
    open_ctx: OpenContext, graph: Any, config: dict[str, Any], value: dict[str, Any]
) -> Event:
    if value.get("type") == "questions":
        return "questions", {
            "questions": value["questions"],
            "round": value.get("round", 0),
            "assumed": value.get("assumed", []),  # "I assumed..." chips (round 1)
            "optional": bool(value.get("optional")),  # the extras: "Answer 4 more" / "Skip"
        }
    return _plan_event(open_ctx, graph, config, checking=False, pending=value)


def _plan_event(
    open_ctx: OpenContext,
    graph: Any,
    config: dict[str, Any],
    checking: bool,
    pending: dict[str, Any] | None = None,
) -> Event:
    """The plan card: early (checking, straight from the Planner) or final (from the approval pause)."""
    values = graph.get_state(config).values
    draft = pending["draft"] if pending else values["draft"]
    care_area = pending.get("care_area") if pending else values.get("care_area")
    flags = pending.get("flags", []) if pending else []
    with open_ctx() as ctx:  # a short read-only transaction: free time for the preview
        preview = plan_service.build_preview(ctx, draft, values.get("answers", {}), care_area, flags)
    preview.checking = checking
    preview.improved = not checking and values.get("revisions", 0) > 0
    return "plan", preview.model_dump(mode="json")
