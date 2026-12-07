"""
router_agent.py — Decides what the user's message is: a new goal, a plan change, chat...

Called by: agents/graph.py (node "router", right after the Safety Gate allows a message)
Calls:     agents/llm.py (FAST model, structured RouterDecision)
Tested in: tests/unit/agents/test_graph.py

A new goal starts a fresh planning round: earlier answers, drafts and questions are cleared,
so one conversation can plan several goals one after another.
"""

from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from app.agents.common import conversation, deps_from, load_prompt
from app.agents.llm import Tier
from app.agents.schemas import Intent, RouterDecision
from app.agents.state import PilotState

FRESH_GOAL: dict[str, Any] = {
    "phase": "clarify",
    "clarify_rounds": 0,
    "clarifier_ready": False,
    "pending_questions": [],
    "questions_asked": [],
    "answers": {},
    "sources": [],
    "draft": None,
    "revision_note": "",
    "revisions": 0,
    "critic_flags": [],
    "goal_id": None,
}


def route(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    decision = deps.llm.structured(Tier.FAST, RouterDecision, load_prompt("router"), conversation(state))
    update: dict[str, Any] = {"intent": decision.intent.value}
    if decision.intent == Intent.NEW_GOAL:
        update.update(FRESH_GOAL)
        # A care area from this message's verdict stays; one from an older goal does not.
        update["care_area"] = state.get("care_area") if state.get("verdict") == "allow_with_care" else None
    return update
