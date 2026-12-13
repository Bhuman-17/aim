"""
Live check of the Library routing (REAL OpenAI calls: six FAST router calls, about $0.01).

Run:  uv run pytest -m live tests/evals/test_rag_routing_live.py -o addopts="" -s
Called by: pytest -m live only (the default run skips it).
Calls:     agents/router_agent.py (real model), agents/graph.py _after_router, tests/fakes (titles).
Tested in: this file.

The six questions from production (13 Dec 2026) with "AIm 10K Training Guide" in the Library: where the
real router plus the code rules send each one. No database, no notes search, no answers.
"""

from datetime import date

import pytest
from langchain_core.messages import HumanMessage

from app.agents.common import AgentDeps
from app.agents.graph import _after_router
from app.agents.llm import OpenAIGateway
from app.agents.router_agent import route
from app.core.config import get_settings
from app.integrations.web_search import NoWebSearch
from tests.fakes.fake_llm import FakeNotes, FakePassage

pytestmark = pytest.mark.live

CASES = [
    ("How long should my warm-up be, and what's in it?", "notes"),
    ("My 10K guide says how many runs per week? Am I on track this week?", "file_progress"),
    ("What shoes should I buy for a 10K?", "notes"),
    ("How many fitness sessions did I plan this week and complete?", "insights"),
    ("Should I drink water before a run?", "notes"),
    ("plan my weekend", "clarifier"),
]


@pytest.mark.parametrize(("question", "expected"), CASES)
def test_library_questions_reach_the_files(question: str, expected: str) -> None:
    settings = get_settings()
    if not settings.openai_api_key:
        pytest.skip("OPENAI_API_KEY not set")
    notes = FakeNotes([FakePassage("d1", "AIm 10K Training Guide", 1, "Run 4 times per week.")])
    deps = AgentDeps(llm=OpenAIGateway(settings), search=NoWebSearch(), today=date.today(), notes=notes)
    state = {"messages": [HumanMessage(question)], "verdict": "allow"}
    update = route(state, {"configurable": {"deps": deps}})
    assert _after_router({**state, **update}) == expected, update.get("intent")
