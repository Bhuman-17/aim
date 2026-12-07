"""
clarifier_agent.py — Asks the few follow-up questions a good plan needs (max 2 rounds).

Called by: agents/graph.py (node "clarifier"; node "ask_questions" pauses for the answers)
Calls:     agents/llm.py (SMART, structured ClarifierOutput), skills/plan_inputs.py (fixed questions)
Tested in: tests/unit/agents/test_graph.py

Each round has at most 5 questions, each with 2-4 tap options:
  * the FIXED questions the plan shape needs (deadline, level, sessions per week...), from
    skills/plan_inputs.py, because dates and numbers must never come from the model;
  * plus the model's own context questions, in the space that is left.
After MAX_CLARIFY_ROUNDS, or when the model says it is ready, only missing fixed questions are asked.
The questions are shown by pausing the graph (LangGraph interrupt) in ask_questions(), a separate
node, so resuming never calls the model a second time.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from app.agents.common import (
    MAX_CLARIFY_ROUNDS,
    MAX_QUESTIONS_PER_ROUND,
    answers_text,
    conversation,
    deps_from,
    load_prompt,
)
from app.agents.llm import Tier
from app.agents.schemas import ClarifierOutput
from app.agents.state import PilotState
from app.skills.plan_inputs import QuestionKind, Shape, required_questions


def clarify(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    rounds = state.get("clarify_rounds", 0)
    answers = state.get("answers", {})
    update: dict[str, Any] = {}
    model_questions: list[dict[str, Any]] = []
    shape = Shape(state.get("plan_shape") or Shape.EFFORT)

    if rounds < MAX_CLARIFY_ROUNDS and not state.get("clarifier_ready"):
        system = load_prompt("clarifier").format(
            max_questions=MAX_QUESTIONS_PER_ROUND,
            preferences=deps.preferences_note,
            round=rounds + 1,
            max_rounds=MAX_CLARIFY_ROUNDS,
        )
        out = deps.llm.structured(Tier.SMART, ClarifierOutput, system, conversation(state))
        shape = out.plan_shape
        update.update(
            goal_title=out.goal_title.strip(),
            domain=out.domain.strip(),
            plan_shape=shape.value,
            clarifier_ready=out.ready,
            clarify_rounds=rounds + 1,
        )
        if not out.ready:
            model_questions = [
                {
                    "id": f"q{rounds + 1}_{q.id}"[:40],
                    "text": q.text.strip(),
                    "kind": QuestionKind.CHOICE.value,
                    "options": [{"label": o.strip(), "value": o.strip()} for o in q.options[:4]],
                    "allow_free_text": True,
                }
                for q in out.questions
                if q.options and len(q.options) >= 2
            ]

    fixed = [question_dict(q) for q in required_questions(shape, deps.today, set(answers))]
    room = max(0, MAX_QUESTIONS_PER_ROUND - len(fixed))
    update["pending_questions"] = fixed + model_questions[:room]
    return update


def ask_questions(state: PilotState) -> dict[str, Any]:
    """Pause until the user answers. Resumed with {"answers": {question_id: value}}."""
    pending = state.get("pending_questions", [])
    reply = interrupt({"type": "questions", "questions": pending, "round": state.get("clarify_rounds", 0)})
    given = (reply or {}).get("answers", {}) if isinstance(reply, dict) else {}
    ids = {q["id"] for q in pending}
    new_answers = {k: str(v).strip()[:300] for k, v in given.items() if k in ids and str(v).strip()}
    answers = {**state.get("answers", {}), **new_answers}
    summary = answers_text(pending, new_answers) or "(no answers)"
    return {
        "answers": answers,
        "pending_questions": [],
        "questions_asked": [*state.get("questions_asked", []), *pending],
        "messages": [HumanMessage(f"My answers:\n{summary}")],
    }


def question_dict(question: Any) -> dict[str, Any]:
    data = asdict(question)
    data["kind"] = question.kind.value
    return data
