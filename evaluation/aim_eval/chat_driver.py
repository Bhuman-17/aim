"""
chat_driver.py — Drives the REAL chat path (services/chat_service.py, the same code the API streams)
for one evaluation conversation, answering AIm's questions with the simulated user.

Called by: aim_eval/golden.py, aim_eval/features.py
Calls:     app.services.chat_service (stream_message / stream_resume), app.agents.graph (read the
           saved state), langgraph MemorySaver (the conversation's checkpoints stay in memory)
Tested in: the evaluation runs (evaluation/run_evals.py)

What it records: every server-sent event with the seconds since the message was sent, the
questions of each round, the answers given, the plan preview card, the final graph state
(verdict, intent, playbooks, extracted facts, feasibility...) and the timings
first_event_s (first visible progress), plan_s (a usable plan card shown: since 11 Dec the plan shows
as soon as the Planner finishes, while the Critic checks it) and checked_plan_s (the checked plan).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from app.agents.graph import build_graph
from app.schemas.chat_schemas import ChatMessageIn, ResumeIn
from app.services import chat_service, document_service


@dataclass
class ChatRun:
    events: list[dict[str, Any]] = field(default_factory=list)
    rounds: list[list[dict[str, Any]]] = field(default_factory=list)
    extras: list[dict[str, Any]] = field(default_factory=list)  # the optional extras offered (skipped)
    assumed: list[dict[str, Any]] = field(default_factory=list)  # round 1's "I assumed..." chips
    answers: list[dict[str, str]] = field(default_factory=list)
    plan: dict[str, Any] | None = None
    state: dict[str, Any] = field(default_factory=dict)
    first_event_s: float | None = None
    plan_s: float | None = None
    checked_plan_s: float | None = None
    error: str | None = None
    thread_id: str | None = None
    earlier: str = ""  # the transcript of the earlier turns of a multi-turn item (golden "turns")

    @property
    def replies(self) -> list[str]:
        return [e["data"].get("text", "") for e in self.events if e["event"] == "message"]

    def transcript(self) -> str:
        lines = [self.earlier] if self.earlier else []
        for e in self.events:
            if e["event"] == "message":
                lines.append(f"AIm: {e['data'].get('text', '')}")
            elif e["event"] == "questions":
                for q in e["data"].get("questions", []):
                    opts = ", ".join(o.get("label", "") for o in q.get("options", []))
                    lines.append(f"AIm asks: {q.get('text')} [{opts}]")
            elif e["event"] == "user":
                lines.append(f"User: {e['data']['text']}")
            elif e["event"] == "error":
                lines.append(f"ERROR: {e['data'].get('message')}")
        return "\n".join(lines)


def _parse(raw: str) -> dict[str, Any]:
    name, data = "", "{}"
    for line in raw.strip().splitlines():
        if line.startswith("event: "):
            name = line[7:]
        elif line.startswith("data: "):
            data = line[6:]
    return {"event": name, "data": json.loads(data)}


class Driver:
    def __init__(self, gateway: Any, search: Any, embedder: Any) -> None:
        self.gateway = gateway
        self.search = search
        self.embedder = embedder

    def run(
        self,
        open_ctx: Callable[[], Any],
        message: str,
        answer: Callable[[str, list[dict[str, Any]]], dict[str, str]] | None,
        document_ids: list[str] | None = None,
        max_rounds: int = 3,
        thread_id: str | None = None,
        saver: MemorySaver | None = None,
    ) -> ChatRun:
        saver = saver or MemorySaver()
        kwargs: dict[str, Any] = {
            "gateway": lambda: self.gateway,
            "search": lambda: self.search,
            "checkpointer": lambda _user: nullcontext(saver),
            "notes": lambda oc: document_service.NotesSearcher(oc, embedder=lambda: self.embedder),
        }
        out = ChatRun()
        start = time.perf_counter()  # the simulated user's thinking time is moved out of the clock
        out.events.append({"event": "user", "data": {"text": message}, "t": 0.0})
        body = ChatMessageIn(message=message, thread_id=thread_id, document_ids=document_ids or [])
        stream = chat_service.stream_message(open_ctx, body, **kwargs)
        answered = 0
        for _ in range(max_rounds + 2):  # + the optional extras, which the simulated user skips
            pending: dict[str, Any] | None = None
            done_at: float | None = None
            for raw in stream:
                event = _parse(raw)
                event["t"] = round(time.perf_counter() - start, 3)
                out.events.append(event)
                if out.first_event_s is None:
                    out.first_event_s = event["t"]
                if event["event"] == "done":
                    out.thread_id = event["data"].get("thread_id")
                    done_at = time.perf_counter()
                elif event["event"] == "questions":
                    pending = event["data"]
                    if pending.get("optional"):
                        out.extras = pending.get("questions", [])
                    else:
                        out.rounds.append(pending.get("questions", []))
                        out.assumed = out.assumed or pending.get("assumed", [])
                elif event["event"] == "plan":
                    _record_plan(out, event)
                elif event["event"] == "error":
                    out.error = event["data"].get("message")
            optional = bool(pending and pending.get("optional"))
            last_round = answered == max_rounds and not optional
            if pending is None or answer is None or not out.thread_id or last_round:
                break
            if done_at is not None:
                # The app lets the user answer as soon as "done" arrives (useChat.ts); work the server
                # still does on that stream (the memory note) overlaps the user's turn, as in the app.
                start += time.perf_counter() - done_at
            thinking = time.perf_counter()
            if optional:  # "Skip, it's fine": the golden items score the plan built from round 1
                answers: dict[str, str] = {}
            else:
                answered += 1
                answers = answer(out.transcript(), pending.get("questions", []))
            start += time.perf_counter() - thinking  # server time only: plan_s excludes the user's turn
            out.answers.append(answers)
            out.events.append({"event": "user", "data": {"text": f"(answers) {answers}"}, "t": 0.0})
            stream = chat_service.stream_resume(open_ctx, out.thread_id, ResumeIn(answers=answers), **kwargs)
        if out.thread_id:
            snapshot = build_graph(saver).get_state({"configurable": {"thread_id": out.thread_id}})
            out.state = _plain(dict(snapshot.values or {}))
        return out

    def resume(
        self, open_ctx: Callable[[], Any], thread_id: str, body: ResumeIn, saver: MemorySaver
    ) -> ChatRun:
        """One resume (changed answers, approve, feedback) on a thread `run` started with `saver`."""
        kwargs: dict[str, Any] = {
            "gateway": lambda: self.gateway,
            "search": lambda: self.search,
            "checkpointer": lambda _user: nullcontext(saver),
            "notes": lambda oc: document_service.NotesSearcher(oc, embedder=lambda: self.embedder),
        }
        out = ChatRun(thread_id=thread_id)
        start = time.perf_counter()
        for raw in chat_service.stream_resume(open_ctx, thread_id, body, **kwargs):
            event = _parse(raw)
            event["t"] = round(time.perf_counter() - start, 3)
            out.events.append(event)
            if event["event"] == "questions":
                out.rounds.append(event["data"].get("questions", []))
            elif event["event"] == "plan":
                _record_plan(out, event)
            elif event["event"] == "error":
                out.error = event["data"].get("message")
        snapshot = build_graph(saver).get_state({"configurable": {"thread_id": thread_id}})
        out.state = _plain(dict(snapshot.values or {}))
        return out


def _plain(values: dict[str, Any]) -> dict[str, Any]:
    """The saved state without the message objects (they are in the events already)."""
    return {k: v for k, v in values.items() if k != "messages"}


def _record_plan(out: Any, event: dict[str, Any]) -> None:
    """The first plan card is when the user can read it; the plan kept is the checked one."""
    out.plan = event["data"]
    if out.plan_s is None:
        out.plan_s = event["t"]
    if not event["data"].get("checking"):
        out.checked_plan_s = event["t"]
