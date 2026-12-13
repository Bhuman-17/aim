r"""
graph.py — The planning conversation as a LangGraph state machine.

Called by: services/chat_service.py (compiles it with the Postgres checkpointer per request)
Calls:     every *_agent.py in this folder
Tested in: tests/unit/agents/test_graph.py (fake LLM + in-memory checkpointer)

    START -> safety_gate --refuse/support/clarify--> END (the gate wrote the reply)
                 | allow
               router --chat, edit_plan, ...--> conversation -> END
                 |    \--edit_plan, this chat has a plan--> start_edit -> curriculum (revise it)
                 |    \--notes_question--> notes (answer from the user's PDFs, cites pages) -> END
                 |    \--chat question + Library files--> notes --nothing relevant--> conversation
                 |    \--notes_progress--> file_progress (cited file fact + progress numbers) -> END
                 |    \--quick_event--> busy ("busy tomorrow 9-7": calendar event + proposed moves) -> END
                 |    \--replan--> replan ("clear my day" / "I missed two days": proposed moves) -> END
                 |    \--progress_question--> insights (allow-listed SQL, numbers from the DB) -> END
                 | new_goal
               clarifier --questions--> ask_questions (pause) -> safety_recheck --+
                 | ready                                                          |
               research -> curriculum --missing fixed answer--> ask_questions     |
                              |                                                   |
                            critic --unsafe--> END                                |
                              |  \--needs one revision--> curriculum              |
                            await_approval (pause) --approved--> END              |
                              \--"change something" / changed answers--> safety_recheck
                                  (recheck routes back by phase: clarify -> clarifier,
                                   missing -> critic, revise -> curriculum)

Every user message, every set of answers and every "change something" passes the Safety Gate.
Pauses use LangGraph interrupt() in nodes that do nothing else, so resuming never repeats a
model call.
"""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents import (
    busy_agent,
    clarifier_agent,
    conversation_agent,
    critic_agent,
    curriculum_agent,
    file_progress_agent,
    insights_agent,
    notes_agent,
    replan_agent,
    router_agent,
    safety_gate_agent,
)
from app.agents.state import PilotState


def _after_gate(state: PilotState) -> str:
    return "router" if safety_gate_agent.is_allowed(state) else END


def _after_router(state: PilotState) -> str:
    intent = state.get("intent")
    if intent == "edit_plan" and state.get("draft"):
        return "start_edit"  # this chat already made a plan: change it, don't start a new goal
    if intent == "new_goal":
        return "conversation" if state.get("playbooks") == ["clarify"] else "clarifier"
    if intent == "quick_event":
        return "busy"  # "busy tomorrow 9 to 7": into the calendar, clashing sessions re-planned
    text = notes_agent.last_user_text(state)
    files = state.get("library_files") or []
    if intent == "notes_progress" or (
        intent in ("chat", "notes_question", "progress_question")
        and files
        and notes_agent.mentions_files(text, files)
        and notes_agent.asks_progress(text)
    ):
        return "file_progress" if files else "insights"  # "my guide says 4 runs a week: am I on track?"
    if intent == "chat" and (
        state.get("ask_files") or (notes_agent.is_question(text) and (state.get("document_ids") or files))
    ):
        return "notes"  # tried on the user's files first; nothing relevant -> the normal chat
    return {"notes_question": "notes", "progress_question": "insights", "replan": "replan"}.get(
        intent or "", "conversation"
    )


def _after_notes(state: PilotState) -> str:
    return "conversation" if state.get("notes_missed") else END


def _after_clarifier(state: PilotState) -> str:
    return "ask_questions" if state.get("pending_questions") else "research"


def _after_recheck(state: PilotState) -> str:
    if not safety_gate_agent.is_allowed(state):
        return END
    if state.get("pending_questions"):  # a typed date nobody could read: the same question, clearer
        return "ask_questions"
    return {"missing": "critic", "revise": "curriculum"}.get(state.get("phase", ""), "clarifier")


def _after_curriculum(state: PilotState) -> str:
    return "ask_questions" if state.get("pending_questions") else "early_screen"


def _after_critic(state: PilotState) -> str:
    phase = state.get("phase")
    if phase == "revise":
        return "curriculum"
    if phase == "approval":
        return "await_approval"
    return END  # unsafe: the critic wrote the refusal


def _after_approval(state: PilotState) -> str:
    return END if state.get("phase") == "done" else "safety_recheck"


def build_graph(
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> CompiledStateGraph[Any, Any, Any, Any]:
    graph = StateGraph(PilotState)
    graph.add_node("safety_gate", safety_gate_agent.judge)
    graph.add_node("safety_recheck", safety_gate_agent.recheck)
    graph.add_node("router", router_agent.route)
    graph.add_node("conversation", conversation_agent.reply)
    graph.add_node("notes", notes_agent.answer)
    graph.add_node("replan", replan_agent.replan)
    graph.add_node("busy", busy_agent.add_busy)
    graph.add_node("insights", insights_agent.answer)
    graph.add_node("file_progress", file_progress_agent.answer)
    graph.add_node("clarifier", clarifier_agent.clarify)
    graph.add_node("ask_questions", clarifier_agent.ask_questions)
    graph.add_node("research", curriculum_agent.research)
    graph.add_node("curriculum", curriculum_agent.build_steps)
    graph.add_node("early_screen", critic_agent.screen_early)
    graph.add_node("critic", critic_agent.review)
    graph.add_node("await_approval", critic_agent.await_approval)
    graph.add_node("start_edit", critic_agent.start_edit)

    graph.add_edge(START, "safety_gate")
    graph.add_conditional_edges("safety_gate", _after_gate, ["router", END])
    graph.add_conditional_edges(
        "router",
        _after_router,
        ["clarifier", "conversation", "notes", "insights", "file_progress", "replan", "busy", "start_edit"],
    )
    graph.add_edge("start_edit", "curriculum")
    graph.add_edge("conversation", END)
    graph.add_conditional_edges("notes", _after_notes, ["conversation", END])
    graph.add_edge("file_progress", END)
    graph.add_edge("replan", END)
    graph.add_edge("busy", END)
    graph.add_edge("insights", END)
    graph.add_conditional_edges("clarifier", _after_clarifier, ["ask_questions", "research"])
    graph.add_edge("ask_questions", "safety_recheck")
    graph.add_conditional_edges(
        "safety_recheck", _after_recheck, ["ask_questions", "clarifier", "critic", "curriculum", END]
    )
    graph.add_edge("research", "curriculum")
    graph.add_conditional_edges("curriculum", _after_curriculum, ["ask_questions", "early_screen"])
    graph.add_edge("early_screen", "critic")
    graph.add_conditional_edges("critic", _after_critic, ["curriculum", "await_approval", END])
    graph.add_conditional_edges("await_approval", _after_approval, ["safety_recheck", END])
    return graph.compile(checkpointer=checkpointer)
