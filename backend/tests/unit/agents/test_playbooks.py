"""
The Orchestrator and its playbooks (agents/playbook_library.py, agents/playbooks/*.json):
every playbook file loads, the router's choice reaches the state, "clarify" gets a friendly prompt
instead of a plan, and the Planner's prompt carries the chosen playbooks' rules.
"""

import pytest

from app.agents import playbook_library as lib
from app.agents.schemas import Intent, PlaybookName, Reply, RouterDecision
from tests.unit.agents.test_graph import ALLOW, interrupt_of, last_reply, planner_script, resume, run, say


@pytest.mark.parametrize("name", [p.value for p in PlaybookName])
def test_every_playbook_file_loads_with_rules(name):
    playbook = lib.get(name)
    assert playbook.name == name and playbook.expert_rules and playbook.router_hint
    assert playbook.default_shape in {"effort", "countdown", "routine", "itinerary"}
    assert sum(playbook.budget_split.values()) in (0, 100)  # a split always adds up


def test_router_menu_lists_every_playbook():
    menu = lib.router_menu()
    assert all(f"- {p.value}:" in menu for p in PlaybookName)


def test_playbooks_reach_the_state_and_the_planner_prompt():
    seen = {}

    def curriculum(system, messages):
        seen["system"] = system
        from tests.unit.agents.test_graph import STEPS

        return STEPS

    script = planner_script(
        RouterDecision=[
            RouterDecision(intent=Intent.NEW_GOAL, playbooks=[PlaybookName.EXAM, PlaybookName.FITNESS])
        ],
        CurriculumOutput=curriculum,
    )
    graph, config, _ = run(script)
    say(graph, config, "GATE and a 5K")
    resume(graph, config, {"answers": {"deadline": "2027-02-01", "level": "beginner"}})
    state = graph.get_state(config).values
    assert state["playbooks"] == ["exam", "fitness"]
    assert "Exam playbook rules" in seen["system"] and "Fitness playbook rules" in seen["system"]


def test_too_vague_gets_a_friendly_prompt_and_no_plan():
    script = {
        "SafetyVerdict": [ALLOW],
        "RouterDecision": [
            RouterDecision(intent=Intent.NEW_GOAL, playbooks=[PlaybookName.CLARIFY, PlaybookName.TRAVEL])
        ],
        "Reply": [
            Reply(text="Happy to help! I can plan an exam, a trip or a 5K. What would you like to plan?")
        ],
    }
    graph, config, llm = run(script)
    result = say(graph, config, "help")
    assert "What would you like to plan" in last_reply(result)
    assert "__interrupt__" not in result and llm.count("ClarifierOutput") == 0
    assert graph.get_state(config).values["playbooks"] == ["clarify"]  # clarify never mixes


def test_skip_fixed_only_when_every_playbook_agrees():
    assert lib.skipped_fixed(lib.chosen(["habit"])) == {"level"}
    assert lib.skipped_fixed(lib.chosen(["habit", "exam"])) == set()
    assert lib.chosen(["nonsense", "travel"])[0].name == "travel"


del interrupt_of  # imported for parity with test_graph helpers
