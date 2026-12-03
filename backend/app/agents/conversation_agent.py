"""
conversation_agent.py — Short, friendly replies for everything that isn't a new plan.

Called by: agents/graph.py (node "conversation": intents chat, edit_plan, quick_event, check_in,
           progress_question until those tools arrive on Day 3 and Day 5)
Calls:     agents/llm.py (FAST, structured Reply)
Tested in: tests/unit/agents/test_graph.py
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from app.agents.common import conversation, deps_from, load_prompt
from app.agents.llm import Tier
from app.agents.schemas import Reply
from app.agents.state import PilotState

INTENT_NOTES = {
    "edit_plan": "The user wants to change a plan.",
    "quick_event": "The user is telling you about a busy time.",
    "check_in": "The user is checking in on a session.",
    "progress_question": "The user is asking about their progress.",
}


def reply(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    note = INTENT_NOTES.get(state.get("intent", ""), "")
    system = load_prompt("conversation").format(intent_note=note)
    out = deps.llm.structured(Tier.FAST, Reply, system, conversation(state))
    return {"messages": [AIMessage(out.text.strip())]}
