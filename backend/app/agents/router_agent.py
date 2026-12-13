"""
router_agent.py — Decides what the user's message is: a new goal, a plan change, chat...

Called by: agents/graph.py (node "router", right after the Safety Gate allows a message)
Calls:     agents/llm.py (FAST model, structured RouterDecision), AgentDeps.notes (the titles of the
           user's Library files, so a question their files can answer is routed to them)
Tested in: tests/unit/agents/test_graph.py, tests/unit/agents/test_rag_chat.py (notes_progress: the
           question split into its file part and its progress part)

The Orchestrator: besides the intent it picks the goal's PLAYBOOKS (agents/playbooks/*.json), which
the one Clarifier / Planner / Critic read. "clarify" alone = too vague to plan: a friendly prompt.
A new goal starts a fresh planning round: earlier answers, drafts and questions are cleared,
so one conversation can plan several goals one after another.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.agents.common import AgentDeps, conversation, deps_from, load_prompt
from app.agents.llm import Tier
from app.agents.playbook_library import PlaybookName, router_menu
from app.agents.schemas import Intent, RouterDecision
from app.agents.state import PilotState

logger = logging.getLogger(__name__)
MAX_TITLES = 10
MAX_PART = 300  # one half of a notes_progress question

FRESH_GOAL: dict[str, Any] = {
    "phase": "clarify",
    "clarify_rounds": 0,
    "weekend_only": False,
    "clarifier_ready": False,
    "pending_questions": [],
    "questions_asked": [],
    "answers": {},
    "extracted": {},
    "sources": [],
    "hotels": [],
    "draft": None,
    "revision_note": "",
    "revisions": 0,
    "critic_flags": [],
    "goal_id": None,
}


def route(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    titles = library_titles(deps)
    system = load_prompt("router").format(playbooks=router_menu(), files=files_fact(titles))
    decision = deps.llm.structured(Tier.FAST, RouterDecision, system, conversation(state))
    update: dict[str, Any] = {"intent": decision.intent.value, "library_files": titles}
    hybrid = decision.intent == Intent.NOTES_PROGRESS
    update["file_question"] = " ".join(decision.file_question.split())[:MAX_PART] if hybrid else ""
    update["progress_question"] = " ".join(decision.progress_question.split())[:MAX_PART] if hybrid else ""
    if decision.intent == Intent.REPLAN:
        update["replan_kind"] = decision.replan_kind or "clear_today"
    playbooks = list(dict.fromkeys(p.value for p in decision.playbooks))
    if PlaybookName.CLARIFY.value in playbooks:
        playbooks = [PlaybookName.CLARIFY.value]  # "too vague" never mixes with a real playbook
    if decision.intent == Intent.NEW_GOAL:
        update.update(FRESH_GOAL)
        update["playbooks"] = playbooks
        # A care area from this message's verdict stays; one from an older goal does not.
        update["care_area"] = state.get("care_area") if state.get("verdict") == "allow_with_care" else None
    return update


def library_titles(deps: AgentDeps) -> list[str]:
    """The titles of the user's Library files (one short query); [] when there are none or it fails."""
    if deps.notes is None:
        return []
    try:
        titles = deps.notes.titles()
    except Exception as error:  # noqa: BLE001 - routing still works, just without the files
        logger.warning("Library titles failed (%s)", type(error).__name__)
        return []
    return [" ".join(t.split())[:80] for t in titles if t.strip()][:MAX_TITLES]


def files_fact(titles: list[str]) -> str:
    """The line the router reads: titles only, never the files' text."""
    if not titles:
        return "The user has no uploaded files."
    return f"The user has {len(titles)} uploaded file(s) in their Library: " + "; ".join(
        f'"{t}"' for t in titles
    )
