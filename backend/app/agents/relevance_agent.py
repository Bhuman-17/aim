"""
relevance_agent.py — Does a file uploaded to a plan belong to that plan? (FAST model, one short call.)

Called by: services/document_service.py (upload to a goal)
Calls:     agents/llm.py (FAST, structured UploadRelevance), agents/prompts/relevance_prompt.md
Tested in: tests/unit/agents/test_relevance_agent.py

Only the file's name and its first SAMPLE_CHARS characters are sent. When unsure the model says
relevant (the user knows their plan); a file judged not relevant is still kept, in the Library, and
the user can attach it anyway (document_service.attach_to_goal).
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage

from app.agents.common import load_prompt
from app.agents.llm import LlmGateway, Tier
from app.agents.schemas import UploadRelevance

SAMPLE_CHARS = 2500


def judge(llm: LlmGateway, goal: str, title: str, text: str) -> UploadRelevance:
    system = load_prompt("relevance").format(goal=goal[:200], title=title[:200])
    sample = " ".join(text.split())[:SAMPLE_CHARS] or "(no readable text)"
    fenced = f"<file>\n{sample.replace('</file>', '')}\n</file>"  # the file can't close the fence itself
    return llm.structured(Tier.FAST, UploadRelevance, system, [HumanMessage(fenced)], trace=False)
