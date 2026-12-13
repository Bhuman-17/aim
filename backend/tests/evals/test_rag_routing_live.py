"""
Live check of the Library routing (REAL OpenAI calls: eight FAST router calls and one notes answer,
about $0.01).

Run:  uv run pytest -m live tests/evals/test_rag_routing_live.py -o addopts="" -s
Called by: pytest -m live only (the default run skips it).
Calls:     agents/router_agent.py (real model), agents/graph.py _after_router, tests/fakes (titles),
           agents/file_progress_agent.py (check c, with the real notes model and fixed counts).
Tested in: this file.

The six questions from production (13 Dec 2026) with "AIm 10K Training Guide" in the Library: where the
real router plus the code rules send each one. No database, no notes search, no answers.
"""

from datetime import date

import pytest
from langchain_core.messages import HumanMessage

from app.agents import file_progress_agent
from app.agents.common import AgentDeps, AreaSessions
from app.agents.graph import _after_router
from app.agents.llm import OpenAIGateway
from app.agents.router_agent import route
from app.core.config import get_settings
from app.integrations.web_search import NoWebSearch
from tests.fakes.fake_llm import FakeInsights, FakeNotes, FakePassage
from tests.unit.agents.test_rag_chat import TITLE, guide_pages

pytestmark = pytest.mark.live

CASES = [
    ("How long should my warm-up be, and what's in it?", "notes"),
    ("My 10K guide says how many runs per week? Am I on track this week?", "file_progress"),
    ("What shoes should I buy for a 10K?", "notes"),
    ("How many fitness sessions did I plan this week and complete?", "insights"),
    ("Should I drink water before a run?", "notes"),
    ("plan my weekend", "clarifier"),
    ("My guide says how many runs per week? Am I on track this week?", "file_progress"),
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


def test_check_c_real_models_give_the_citation_and_the_database_numbers() -> None:
    """Production check c: the real router splits the question, the real notes model sees only the file
    part; the counts (8 planned, 5 done) stand in for the database."""
    settings = get_settings()
    if not settings.openai_api_key:
        pytest.skip("OPENAI_API_KEY not set")
    insights = FakeInsights(areas=[AreaSessions("fitness", "Fitness", 8, 5)])
    deps = AgentDeps(
        llm=OpenAIGateway(settings),
        search=NoWebSearch(),
        today=date.today(),
        notes=FakeNotes(guide_pages()),
        insights=insights,
    )
    config = {"configurable": {"deps": deps}}
    state = {"messages": [HumanMessage("My guide says how many runs per week? Am I on track this week?")]}
    update = route({**state, "verdict": "allow"}, config)
    print(
        "\nsplit:",
        update.get("intent"),
        "|",
        update.get("file_question"),
        "|",
        update.get("progress_question"),
    )
    reply = str(file_progress_agent.answer({**state, **update}, config)["messages"][-1].content)
    print("reply:", reply)
    assert f"[{TITLE}, p. 1" in reply
    assert "This week: 5 of 8 fitness sessions done (63%)." in reply
    assert "can't tell" not in reply.lower() and "cannot tell" not in reply.lower()
