"""
curriculum_agent.py — Finds sources, then turns the goal and answers into ordered, sourced steps.

Called by: agents/graph.py (nodes "research" and "curriculum")
Calls:     integrations/web_search.py (through AgentDeps.search), the user's notes (through
           AgentDeps.notes, only when PDFs are attached to the chat), agents/llm.py (SMART,
           structured CurriculumOutput), skills/effort_estimator.py, skills/plan_inputs.py
Tested in: tests/unit/agents/test_graph.py

The model chooses LABELS: plan shape, step size, lead time, which search result backs a step.
The code turns them into numbers and links:
  * minutes per step come from skills/effort_estimator.py (size x the user's level);
  * a source is the search result the model picked by index, so links are always real pages;
    passages from attached notes come first, and a step based on one cites the document and page
    the database stored for that passage ("[p. N]"), never a page the model wrote;
  * the plan shape is checked against the user's answers (skills/plan_inputs.py). If the shape
    needs an answer the user hasn't given (e.g. a countdown needs a fixed date), the graph asks
    that fixed question next instead of guessing.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.clarifier_agent import question_dict
from app.agents.common import conversation, deps_from, load_prompt
from app.agents.llm import Tier
from app.agents.playbook_library import chosen, rules_text
from app.agents.schemas import CurriculumOutput
from app.agents.state import PilotState
from app.skills.effort_estimator import SkillLevel, estimate_step_minutes
from app.skills.plan_inputs import (
    InvalidAnswerError,
    MissingAnswersError,
    Shape,
    fixed_question,
    parse_plan_inputs,
    scheduling_shape,
)

logger = logging.getLogger(__name__)

MAX_SOURCES = 8
MAX_NOTE_SOURCES = 6
CARE_RULES = {
    "health": "This touches health: keep it gentle and gradual, and include a step to check with a doctor.",
    "money": "This touches money: budgeting and admin only, no investment, trading or betting advice.",
    "legal": (
        "This touches legal matters: organise documents and steps, and include a step to consult a lawyer."
    ),
}


def research(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    topic = state.get("goal_title") or "my goal"
    query = f"{topic} ({state.get('domain', '')}): step-by-step guide"
    sources: list[dict[str, Any]] = note_sources(state, deps, f"{topic} {state.get('domain', '')}")
    try:
        results = deps.search.search(query, max_results=MAX_SOURCES)
    except Exception as error:  # noqa: BLE001 - planning goes on without sources; the Critic flags it
        logger.warning("Research failed (%s)", type(error).__name__)
        results = []
    sources += [{"kind": "url", "title": r.title, "url": r.url, "snippet": r.snippet} for r in results]
    return {"sources": sources}


def note_sources(state: PilotState, deps: Any, question: str) -> list[dict[str, Any]]:
    """Passages from the notes attached to this chat (none attached -> none searched)."""
    document_ids = state.get("document_ids") or []
    if deps.notes is None or not document_ids:
        return []
    try:
        passages = deps.notes.search(question, document_ids)
    except Exception as error:  # noqa: BLE001 - planning goes on with web sources only
        logger.warning("Notes search failed (%s)", type(error).__name__)
        return []
    return [
        {
            "kind": "document",
            "document_id": p.document_id,
            "title": p.document_title,
            "page": p.page,
            "snippet": p.text,
        }
        for p in passages[:MAX_NOTE_SOURCES]
    ]


def source_label(source: dict[str, Any]) -> str:
    if source.get("kind") == "document":
        return f"[Your notes] {source['title']}, p. {source['page']}"
    return f"{source['title']} - {source['url']}"


def source_ref(source: dict[str, Any]) -> dict[str, Any]:
    if source.get("kind") == "document":
        return {
            "kind": "document",
            "document_id": source["document_id"],
            "title": source["title"],
            "page": source["page"],
        }
    return {"kind": "url", "url": source["url"], "title": source["title"]}


def build_steps(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    sources = state.get("sources", [])
    listing = "\n".join(f"{i}: {source_label(s)} - {s['snippet'][:300]}" for i, s in enumerate(sources))
    revision = state.get("revision_note", "")
    system = load_prompt("curriculum").format(
        shape_hint=state.get("plan_shape", "effort"),
        playbook_rules=rules_text(chosen(state.get("playbooks"))),
        facts=", ".join(f"{k}: {v}" for k, v in state.get("extracted", {}).items()) or "(none)",
        profile=deps.profile_note or "(nothing saved)",
        today=deps.today.isoformat(),
        care_rule=CARE_RULES.get(state.get("care_area") or "", ""),
        sources=listing or "(no search results: set source_index to null)",
        revision=f"\nFix these problems from the review:\n{revision}" if revision else "",
    )
    out = deps.llm.structured(Tier.SMART, CurriculumOutput, system, conversation(state))
    shape = Shape(out.plan_shape)
    answers = state.get("answers", {})
    level = _level(answers)

    steps = []
    for position, step in enumerate(out.steps, start=1):
        index = step.source_index
        source = sources[index] if index is not None and 0 <= index < len(sources) else None
        steps.append(
            {
                "position": position,
                "title": step.title.strip()[:300],
                "description": step.description.strip(),
                "size": step.size.value,
                "lead_time": step.lead_time.value,
                "prereq_positions": sorted({p for p in step.prereq_positions if 1 <= p < position}),
                "optional": step.optional,
                "est_minutes": estimate_step_minutes(step.size, level),
                "source_ref": source_ref(source) if source else None,
            }
        )
    draft = {
        "title": out.title.strip()[:300],
        "domain": out.domain.strip()[:80],
        "plan_shape": shape.value,
        "summary": out.summary.strip(),
        "steps": steps,
    }
    update: dict[str, Any] = {
        "draft": draft,
        "plan_shape": shape.value,
        "revision_note": "",
        "pending_questions": [],
    }

    missing = missing_inputs(shape, answers, deps.today)
    if missing:
        update["pending_questions"] = [
            question_dict(fixed_question(qid, shape, deps.today)) for qid in missing
        ]
        update["phase"] = "missing"
    return update


def missing_inputs(shape: Shape, answers: dict[str, str], today: Any) -> list[str]:
    """Which fixed questions still need (valid) answers for this shape."""
    try:
        parse_plan_inputs(scheduling_shape(shape), answers, today)
    except MissingAnswersError as error:
        return error.question_ids
    except InvalidAnswerError as error:
        return [error.question_id]
    return []


def _level(answers: dict[str, str]) -> SkillLevel:
    try:
        return SkillLevel(answers.get("level", "").strip().lower())
    except ValueError:
        return SkillLevel.INTERMEDIATE


def revision_request(feedback: str) -> HumanMessage:
    return HumanMessage(f"Please change the plan: {feedback}")
