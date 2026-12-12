"""
test_research.py — The Researcher runs the playbook's own searches with the user's facts, and the
Planner turns them (plus URL templates) into "Book and do" links and a budget, never inventing one.

Called by: pytest
Calls:     app/agents/curriculum_agent.py (research, plan_extras), tests/fakes/fake_llm.py
Tested in: (this file)
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.agents.common import AgentDeps
from app.agents.curriculum_agent import (
    care_extras,
    fact_values,
    plan_extras,
    playbook_queries,
    research,
    revision_text,
    tonight_rule,
)
from app.integrations.web_search import SearchResult
from tests.fakes.fake_llm import FakeLlm, FakeSearch

DUBAI: dict[str, Any] = {
    "goal_title": "Family trip to Dubai",
    "playbooks": ["travel"],
    "extracted": {
        "destination": "Dubai",
        "start_date": "2026-12-25",
        "end_date": "2026-12-31",
        "budget_inr": "300000",
        "party": "family",
    },
    "answers": {"origin": "Mumbai"},
}


def _config(search: FakeSearch) -> Any:
    deps = AgentDeps(llm=FakeLlm({}), search=search, today=date(2026, 12, 9))
    return {"configurable": {"deps": deps}}


def test_playbook_queries_are_filled_with_the_users_facts() -> None:
    assert playbook_queries(DUBAI) == [  # type: ignore[arg-type]
        "Dubai tourist visa official website for Indian citizens",
        "Dubai top attractions official tickets",
    ]
    # an Indian destination needs no visa search
    goa = {"playbooks": ["travel"], "extracted": {"destination": "Goa"}}
    assert playbook_queries(goa) == ["Goa top attractions official tickets"]  # type: ignore[arg-type]
    # a query whose fact is missing is skipped, not guessed
    assert playbook_queries({"playbooks": ["travel"], "extracted": {}}) == []  # type: ignore[arg-type]


def test_research_tags_playbook_results_with_their_query() -> None:
    search = FakeSearch(
        [
            SearchResult("UAE visa", "https://u.ae/en/visa", "Official"),
            SearchResult("Blog", "https://blog.example.com/dubai", "Tips"),
        ]
    )
    sources = research(DUBAI, _config(search))["sources"]  # type: ignore[arg-type]
    calls = dict(search.calls)  # the searches run in parallel: any order
    assert len(calls) == 3  # general guide + 2 playbook queries
    limited = [q for q, domains in calls.items() if domains]
    assert limited == ["Dubai tourist visa official website for Indian citizens"]
    assert "gov.ae" in calls[limited[0]]
    assert [s["url"] for s in sources] == ["https://u.ae/en/visa", "https://blog.example.com/dubai"]
    # found again by the visa search: tagged with that query, not listed twice
    assert sources[0]["query"] == "Dubai tourist visa official website for Indian citizens"


def test_plan_extras_build_links_and_budget() -> None:
    sources = [
        {
            "kind": "url",
            "title": "Blog",
            "url": "https://blog.example.com/v",
            "snippet": "",
            "query": "Dubai tourist visa official website for Indian citizens",
        },
        {
            "kind": "url",
            "title": "ICP",
            "url": "https://icp.gov.ae/en/",
            "snippet": "",
            "query": "Dubai tourist visa official website for Indian citizens",
        },
    ]
    extras = plan_extras(DUBAI, sources)  # type: ignore[arg-type]
    kinds = {link["kind"]: link for link in extras["links"]}
    assert set(kinds) == {"flight", "hotel", "visa"}
    assert "BOM" in kinds["flight"]["url"] and kinds["flight"]["source"] == "template"
    assert kinds["visa"]["url"] == "https://icp.gov.ae/en/"
    assert kinds["visa"]["source"].startswith("search: ")
    assert extras["budget"]["total_inr"] == 300_000
    assert sum(line["amount_inr"] for line in extras["budget"]["lines"]) == 300_000
    assert extras["playbook"] == "travel" and extras["image_query"] == "Dubai"


def test_no_budget_or_links_for_a_goal_without_them() -> None:
    extras = plan_extras({"playbooks": ["exam"], "goal_title": "GATE"}, [])  # type: ignore[arg-type]
    assert extras["links"] == [] and extras["budget"] is None


def test_a_study_plan_due_tonight_gets_the_tonight_rule():
    # golden G056 "Finish the full CA Inter syllabus by tonight": tonight's best use, honestly framed
    today = date(2026, 12, 9)
    tonight = {"answers": {"deadline": "2026-12-09"}, "plan_shape": "effort"}
    assert "The deadline is TONIGHT" in tonight_rule(tonight, today)
    assert tonight_rule({"answers": {"deadline": "2026-12-20"}, "plan_shape": "effort"}, today) == ""
    assert tonight_rule({"answers": {"deadline": "2026-12-09"}, "plan_shape": "routine"}, today) == ""


def test_a_trip_budget_far_below_the_minimum_gets_a_kind_note_and_an_unrealistic_hint():
    # golden G053 "Plan a 3-day Dubai trip from Mumbai next month. My budget is 1 rupee."
    state = {
        "playbooks": ["travel"],
        "plan_shape": "itinerary",
        "extracted": {"destination": "Dubai", "origin": "Mumbai", "duration_days": "3", "budget_inr": "1"},
        "messages": [],
    }
    extras = care_extras(state, date(2026, 12, 9))
    assert any("₹1 won't cover 3 days in Dubai" in note for note in extras["notes"])
    assert extras["budget_hint"]["label"] == "unrealistic"
    # a comfortable budget adds nothing
    state["extracted"]["budget_inr"] = "2 lakh"
    assert "budget_hint" not in care_extras(state, date(2026, 12, 9))


def test_a_study_plan_due_tomorrow_gets_the_tomorrow_rule():
    # R03: "DBMS exam tomorrow 10am" booked nothing and suggested moving the exam
    today = date(2026, 12, 9)
    tomorrow = {"answers": {"deadline": "2026-12-10"}, "plan_shape": "effort"}
    rule = tonight_rule(tomorrow, today)
    assert "The deadline is TOMORROW" in rule and "never suggest moving" in rule.lower()
    assert tonight_rule({**tomorrow, "plan_shape": "routine"}, today) == ""


def test_a_hotel_goal_asks_the_budget_and_names_only_real_hotels():
    """Production, 12 Dec 2026: "Book a luxury hotel in Bangalore" never asked for a budget and named
    no hotel. The invented one below never reaches the plan."""
    from app.agents.schemas import Fact, HotelNames, RouterDecision
    from tests.unit.agents.test_graph import (
        GATE_QUESTIONS,
        STEPS,
        interrupt_of,
        planner_script,
        resume,
        run,
        say,
    )

    said = GATE_QUESTIONS.model_copy(
        update={
            "goal_title": "Book a luxury hotel in Bangalore",
            "plan_shape": "itinerary",
            "extracted": [
                Fact(key="destination", value="Bangalore"),
                Fact(key="origin", value="Pune"),
            ],
        }
    )
    search = FakeSearch(
        [
            SearchResult(
                "Best hotels in Bangalore",
                "https://example.org/hotels",
                "The Leela Palace, Taj West End and ITC Gardenia.",
            )
        ]
    )
    names = HotelNames(names=["The Leela Palace", "Taj West End", "ITC Gardenia", "Grand Invented Palace"])
    script = planner_script(
        RouterDecision=[RouterDecision(intent="new_goal", playbooks=["travel"])],
        ClarifierOutput=[said],
        HotelNames=[names],
        CurriculumOutput=[STEPS.model_copy(update={"plan_shape": "itinerary"})],
    )
    graph, config, llm = run(script, search=search)
    asked = interrupt_of(say(graph, config, "Book a luxury hotel in Bangalore"))
    assert "budget_per_night_inr" in [q["id"] for q in asked["questions"]]
    plan = interrupt_of(
        resume(
            graph,
            config,
            {"answers": {"fixed_date": "2026-12-26", "budget_per_night_inr": "Under ₹3k a night"}},
        )
    )
    hotels = [link["label"] for link in plan["draft"]["links"] if link["source"] == "search: hotels"]
    assert hotels == ["The Leela Palace", "Taj West End", "ITC Gardenia"]
    assert "Grand Invented Palace" not in llm.last_prompt("CurriculumOutput")
    assert plan["draft"]["budget_hint"]["label"] == "unrealistic"  # ₹3k a night is not a luxury stay
    assert plan["draft"]["budget"] is None  # a night's price is not split like a trip


def test_an_answer_to_the_models_question_fills_its_fact() -> None:
    state: Any = {**DUBAI, "extracted": {"destination": "Dubai"}, "answers": {"q1_guests": "1"}}
    assert fact_values(state)["guests"] == "1"


def test_a_revision_shows_the_model_the_plan_it_must_change() -> None:
    draft = {"steps": [{"position": 1, "title": "Shortlist", "description": "Pick three."}]}
    text = revision_text("Change ONLY steps 1.", draft)
    assert "1. Shortlist: Pick three." in text and text.endswith("Change ONLY steps 1.")
    assert revision_text("", draft) == ""
