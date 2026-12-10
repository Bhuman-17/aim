"""
playbook_library.py — Loads the playbooks: data files with the expert rules and one example plan
for each kind of goal (travel, exam, fitness, project, career, event, money, habit, mixed, clarify).

Called by: agents/router_agent.py (the menu), agents/clarifier_agent.py, agents/curriculum_agent.py
           (the Planner), agents/critic_agent.py, services/plan_service.py (budget split, link kinds)
Calls:     agents/playbooks/<name>.json
Tested in: tests/unit/agents/test_playbooks.py

One Planner, many playbooks: the Orchestrator (router) picks one or more playbooks for a goal, and
the same Clarifier / Planner / Critic read the chosen playbooks' rules. Adding a kind of goal is a new
JSON file, not a new agent. Playbooks hold rules and fixed tables (e.g. budget split percentages),
never anything the model fills in.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Any

FOLDER = Path(__file__).parent / "playbooks"


class PlaybookName(StrEnum):
    TRAVEL = "travel"
    EXAM = "exam"
    FITNESS = "fitness"
    PROJECT = "project"
    CAREER = "career"
    EVENT = "event"
    MONEY = "money"
    HABIT = "habit"
    MIXED = "mixed"
    CLARIFY = "clarify"


@dataclass(frozen=True)
class Playbook:
    name: str
    label: str
    router_hint: str
    default_shape: str
    skip_fixed: list[str] = field(default_factory=list)
    clarify_focus: list[str] = field(default_factory=list)
    expert_rules: list[str] = field(default_factory=list)
    search_queries: list[str] = field(default_factory=list)
    link_kinds: list[str] = field(default_factory=list)
    budget_split: dict[str, int] = field(default_factory=dict)
    example_plan: dict[str, Any] = field(default_factory=dict)
    max_questions: int = 3  # per clarifying round (skills/question_filter.py may lower it)
    fixed_defaults: dict[str, str] = field(default_factory=dict)  # e.g. a habit starts with 4 weeks


@cache
def get(name: str) -> Playbook:
    data = json.loads((FOLDER / f"{PlaybookName(name).value}.json").read_text(encoding="utf-8"))
    return Playbook(**data)


def chosen(names: list[str] | None) -> list[Playbook]:
    """The playbooks of a goal, in order, unknown names dropped (never empty: falls back to none)."""
    out = []
    for name in names or []:
        try:
            out.append(get(name))
        except ValueError:
            continue
    return out


def router_menu() -> str:
    return "\n".join(f"- {p.value}: {get(p.value).router_hint}" for p in PlaybookName)


def rules_text(playbooks: list[Playbook]) -> str:
    """The expert rules and example plans for a prompt."""
    if not playbooks:
        return "(no playbook: use general good planning practice)"
    parts = []
    for p in playbooks:
        rules = "\n".join(f"  - {r}" for r in p.expert_rules)
        parts.append(f"{p.label} playbook rules:\n{rules}")
        if p.example_plan.get("steps"):
            steps = "; ".join(p.example_plan["steps"])
            parts.append(f"  Example plan ({p.example_plan['goal']}): {steps}")
    return "\n".join(parts)


def focus_text(playbooks: list[Playbook]) -> str:
    items = [f for p in playbooks for f in p.clarify_focus]
    return "; ".join(items) if items else "only what changes the plan's steps"


def question_caps(playbooks: list[Playbook]) -> list[int]:
    return [p.max_questions for p in playbooks]


def fixed_defaults(playbooks: list[Playbook]) -> dict[str, str]:
    """Answers a playbook assumes when the user did not say (the first playbook wins)."""
    out: dict[str, str] = {}
    for p in reversed(playbooks):
        out.update(p.fixed_defaults)
    return out


def skipped_fixed(playbooks: list[Playbook]) -> set[str]:
    """Fixed questions these playbooks don't need (e.g. 'level' for a habit); only when ALL agree."""
    if not playbooks:
        return set()
    sets = [set(p.skip_fixed) for p in playbooks]
    return set.intersection(*sets)
