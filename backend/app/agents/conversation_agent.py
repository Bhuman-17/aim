"""
conversation_agent.py — Short, friendly replies for everything that isn't a new plan.

Called by: agents/graph.py (node "conversation": intents chat, edit_plan, quick_event, check_in)
Calls:     agents/llm.py (FAST, structured Reply)
Tested in: tests/unit/agents/test_graph.py
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.common import conversation, deps_from, load_prompt, voice
from app.agents.llm import Tier
from app.agents.schemas import Reply
from app.agents.state import PilotState
from app.skills.care_rules import BOOKING_NOTE, asks_to_book_or_pay

VAGUE_NOTE = (
    "The message is too vague to plan. Do not make a plan. Reply warmly in 2-3 sentences with 3-4 short "
    "example goals AIm can plan (e.g. an exam, a trip, a fitness goal, a project) and ask what they'd "
    "like to plan."
)
INTENT_NOTES = {
    "edit_plan": "The user wants to change a plan.",
    "quick_event": "The user is telling you about a busy time.",
    "check_in": "The user is checking in on a session.",
}


def reply(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    note = INTENT_NOTES.get(state.get("intent", ""), "")
    if state.get("intent") == "new_goal" and state.get("playbooks") == ["clarify"]:
        note = VAGUE_NOTE
    system = load_prompt("conversation").format(intent_note=note) + voice(deps)
    out = deps.llm.structured(Tier.FAST, Reply, system, conversation(state))
    text = out.text.strip()
    if asks_to_book_or_pay([_last_user_text(state)]) and BOOKING_NOTE not in text:
        text = f"{text}\n\n{BOOKING_NOTE}"  # fixed words: AIm never books or pays
    return {"messages": [AIMessage(text)]}


def _last_user_text(state: PilotState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""
