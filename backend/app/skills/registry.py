"""
registry.py — The list of governed skills and which agents are allowed to call each one.

Called by: agents/graph.py (to give each agent only its own tools), tests
Calls:     every skill module in this folder
Tested in: tests/unit/skills/test_registry.py

Why: an agent can only use a skill that is registered here for it. This keeps "who may do
which maths" in one readable place, the same idea as FinDoc's governed.py.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.skills.conflict_checker import find_conflicts
from app.skills.effort_estimator import estimate_step_minutes
from app.skills.priority_score import calculate_priority_score
from app.skills.replanner import rebook_missed, replan_for_event
from app.skills.scheduler import schedule_steps
from app.skills.slot_finder import find_free_slots


@dataclass(frozen=True)
class GovernedSkill:
    name: str
    category: str
    function: Callable[..., object]
    allowed_agents: frozenset[str]
    description: str


SKILLS: dict[str, GovernedSkill] = {
    skill.name: skill
    for skill in [
        GovernedSkill(
            name="priority-score",
            category="planning",
            function=calculate_priority_score,
            allowed_agents=frozenset({"curriculum", "replanner"}),
            description="Deadline + priority + importance -> score 0 to 100",
        ),
        GovernedSkill(
            name="effort-estimator",
            category="planning",
            function=estimate_step_minutes,
            allowed_agents=frozenset({"curriculum"}),
            description="Step size x user level x calibration -> minutes",
        ),
        GovernedSkill(
            name="slot-finder",
            category="calendar",
            function=find_free_slots,
            allowed_agents=frozenset({"curriculum", "replanner", "insights"}),
            description="Free time between busy blocks inside working hours",
        ),
        GovernedSkill(
            name="scheduler",
            category="calendar",
            function=schedule_steps,
            allowed_agents=frozenset({"curriculum", "replanner"}),
            description="Places steps into free slots in order, before the deadline",
        ),
        GovernedSkill(
            name="conflict-checker",
            category="calendar",
            function=find_conflicts,
            allowed_agents=frozenset({"replanner"}),
            description="Which sessions a new event clashes with, and what to do with each",
        ),
        GovernedSkill(
            name="replanner",
            category="calendar",
            function=replan_for_event,
            allowed_agents=frozenset({"replanner"}),
            description="Moves or shortens only the clashing sessions, keeping order and deadline",
        ),
        GovernedSkill(
            name="rebook-missed",
            category="calendar",
            function=rebook_missed,
            allowed_agents=frozenset({"replanner"}),
            description="Finds new time for missed or partly done work before the deadline",
        ),
    ]
}


def skills_for_agent(agent_name: str) -> list[GovernedSkill]:
    """Return only the skills this agent is allowed to use."""
    return [skill for skill in SKILLS.values() if agent_name in skill.allowed_agents]
