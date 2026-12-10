"""
memory_agent.py — The Memory Keeper: picks lasting facts about the user out of their latest message.

Called by: services/memory_service.py (after a chat turn has been answered)
Calls:     agents/llm.py (FAST model, structured MemoryOutput)
Tested in: tests/unit/services/test_memory_service.py

The model only PROPOSES facts. skills/memory_rules.py decides what may be stored (no health details
unless the user explicitly asked), and the service writes them. Runs outside the LangGraph graph,
after the reply, so it never slows the answer down.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage

from app.agents.common import load_prompt
from app.agents.llm import LlmGateway, Tier
from app.agents.schemas import MemoryOutput


def extract(llm: LlmGateway, message: str, known: dict[str, str]) -> MemoryOutput:
    listing = "\n".join(f"- {k}: {v}" for k, v in sorted(known.items())) or "(nothing yet)"
    system = load_prompt("memory").format(known=listing)
    return llm.structured(Tier.FAST, MemoryOutput, system, [HumanMessage(message)])
