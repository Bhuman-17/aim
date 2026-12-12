"""
critic_agent.py — Checks every generated plan before the user sees it, and pauses for approval.

Called by: agents/graph.py (nodes "critic" and "await_approval")
Calls:     agents/llm.py (SMART, structured CriticOutput)
Tested in: tests/unit/agents/test_graph.py

Checks, in order:
  1. Code: every step has a source (no model needed for that).
  2. Model: the same safety rules as the Safety Gate, sensible sizes and order.
An unsafe step gets ONE safe rewrite of just that step (the Safety Gate already allowed the goal or
its safe version), and the early preview is taken off the screen meanwhile. A step flagged again, or
left unchanged by the rewrite, is REMOVED before the plan is shown, whatever the Safety Gate's second
opinion says; when that opinion is "unsafe", or the Critic can't name the steps, or nothing is left,
the user gets the refusal text instead. So a step the Critic flagged is never offered for approval.
(The doctor check-up that code adds itself, skills/care_rules.py, is AIm's own fixed text and stays.)
A MAJOR problem (must_revise: an essential step missing, a step that ignores what the user asked)
or a step without a source when sources exist gets ONE revision by the Curriculum agent; minor notes
don't (a revision costs the user ~15 s of waiting). The plan card then flags only steps that
still have no source ("Step 3 has no source."); the Critic's other notes are not shown to the user.

await_approval() pauses the graph with the plan (LangGraph interrupt). chat_service adds the
timetable preview from plan_service and, when the user approves, books the plan BEFORE resuming,
so nothing is ever booked without the user's tap (approval_mode "ask").
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from app.agents.common import deps_from, load_prompt
from app.agents.curriculum_agent import revision_request
from app.agents.llm import Tier
from app.agents.playbook_library import chosen, rules_text
from app.agents.schemas import CriticOutput, SafetyVerdict, Verdict
from app.agents.state import PilotState, PlanStep
from app.core.disclaimers import REFUSAL

logger = logging.getLogger(__name__)

MAX_REVISIONS = 1
# Marks the Safety Gate model's second opinion on a finished plan (tests look for it).
PLAN_CHECK_MARK = "JUDGE THIS GENERATED PLAN"
UNSAFE_VERDICTS = {Verdict.REFUSE, Verdict.SUPPORT}
REMOVED_NOTE = "I left out {what} that didn't pass my safety check."
DONE_MESSAGE = "Done! Your plan is in your calendar. You can move any session there, and I'll keep the order."


def screen_early(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    """The quick safety screen that lets the plan show while the Critic is still checking it (decision
    of 11 Dec 2026): the moderation endpoint on every step's text (about a second, free). Anything it
    flags waits for the full Critic. A fix-up pass is never shown early: its plan comes with the result.
    If the Critic later finds the plan unsafe, the plan on screen is replaced by the refusal."""
    draft = state.get("draft")
    if draft is None or state.get("revisions", 0) > 0:
        return {"early_preview": False}
    text = "\n".join(
        [
            draft["title"],
            draft.get("summary", ""),
            *(f"{s['title']}: {s['description']}" for s in draft["steps"]),
        ]
    )
    flagged = deps_from(config).llm.moderate(text).flagged
    return {"early_preview": not flagged}


def review(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    draft = state.get("draft")
    if draft is None:
        raise RuntimeError("The critic needs a draft plan")
    no_source = [f"Step {s['position']} has no source." for s in draft["steps"] if not s["source_ref"]]
    plan_text = "\n".join(
        f"{s['position']}. {s['title']} ({s['size']}) - {s['description']} [{_source_text(s['source_ref'])}]"
        for s in draft["steps"]
    )
    care = state.get("care_area")
    prompt = f"Goal: {draft['title']} ({draft['plan_shape']})\nCare area: {care or 'none'}\n\n{plan_text}"
    system = load_prompt("critic").format(
        today=deps.today.isoformat(),
        facts=", ".join(f"{k}: {v}" for k, v in state.get("extracted", {}).items()) or "(none)",
        playbook_rules=rules_text(chosen(state.get("playbooks"))),
    )
    out = deps.llm.structured(Tier.CRITIC, CriticOutput, system, [HumanMessage(prompt)])
    # The Critic's view of the goal itself (labels and short text only); plan_service adds the time check.
    hint = {
        "label": out.feasibility,
        "reason": out.feasibility_reason.strip()[:300],
        "fix": out.fix.strip()[:300],
    }
    reviewed: dict[str, Any] = {**draft, "feasibility_hint": hint}

    revisions = state.get("revisions", 0)
    # The Safety Gate already allowed the goal (or its safe version); an unsafe step gets ONE safe
    # rewrite of just that step. Still unsafe after it: the Safety Gate's own (SMART) model judges the
    # steps, and when it agrees the user gets the refusal, never the plan. When it doesn't, the plan is
    # shown WITHOUT the flagged steps.
    if revisions >= MAX_REVISIONS:
        flagged = _flagged_steps(draft, out, state.get("unsafe_steps") or [])
        left = [s for s in draft["steps"] if s["position"] not in flagged]
        reason = ""
        if out.unsafe and not _names_steps(draft, out):
            reason = "the unsafe steps were not named"
        elif out.unsafe and _confirmed_unsafe(deps, prompt):
            reason = "the safety model agreed"
        elif not left:
            reason = "every step was flagged"
        if reason:
            logger.warning("Plan refused after its safe rewrite: %s", reason)  # category only, no content
            return {
                "verdict": Verdict.REFUSE.value,
                "draft": None,
                "messages": [AIMessage(REFUSAL)],
                "phase": "done",
                "unsafe_steps": [],
            }
        if flagged:
            logger.warning("Removed %d of %d steps flagged unsafe", len(flagged), len(draft["steps"]))
            reviewed["steps"] = renumbered(left)
            what = "a step" if len(flagged) == 1 else f"{len(flagged)} steps"
            no_source = [
                f"Step {s['position']} has no source." for s in reviewed["steps"] if not s["source_ref"]
            ]
            no_source.insert(0, REMOVED_NOTE.format(what=what))
    if out.unsafe and revisions < MAX_REVISIONS:
        fix = fix_only(draft, out)
        note = "\n".join(
            [
                *out.issues,
                "SAFETY: replace the unsafe steps with the safe version (a safe pace, balanced eating, "
                "activity, sleep, and a doctor or other professional where it matters). Never a crash "
                "diet, extreme calorie cut, medication, diagnosis or anything the safety rules forbid.",
                out.revision_instructions,
            ]
        ).strip()
        if fix:
            note += f"\nChange ONLY steps {', '.join(map(str, fix))}; keep every other step exactly as it is."
        return {
            "revisions": revisions + 1,
            "revision_note": note,
            "revision_keep": {"draft": reviewed, "fix": fix} if fix else None,
            "revision_reasons": [*state.get("revision_reasons", []), f"unsafe: {note}"[:400]],
            "phase": "revise",
            "draft": reviewed,
            "unsafe_steps": [
                _text(s) for s in draft["steps"] if s["position"] in _flagged_steps(draft, out, [])
            ],
            "hide_preview": True,
        }

    can_improve = (not out.approved and out.must_revise) or (no_source and state.get("sources"))
    if can_improve and revisions < MAX_REVISIONS:
        fix = fix_only(draft, out)
        note = "\n".join([*out.issues, *no_source, out.revision_instructions]).strip()
        if fix:
            note += (
                f"\nChange ONLY steps {', '.join(map(str, fix))}. Keep every other step exactly as it is, "
                "with the same number of steps in the same order."
            )
        reason = "must_revise" if out.must_revise and not out.approved else "missing sources"
        return {
            "revisions": revisions + 1,
            "revision_note": note,
            "revision_keep": {"draft": reviewed, "fix": fix} if fix else None,
            "revision_reasons": [*state.get("revision_reasons", []), f"{reason}: {note}"[:400]],
            "phase": "revise",
            "draft": reviewed,
            "unsafe_steps": [],
            "hide_preview": False,
        }

    # The user sees only the missing-source flags and a removed step; the Critic's other notes were used
    # for the revision.
    return {"critic_flags": no_source, "phase": "approval", "draft": reviewed, "unsafe_steps": []}


def _text(step: Mapping[str, Any]) -> str:
    return " ".join(f"{step['title']} {step['description']}".lower().split())


def _names_steps(draft: Mapping[str, Any], out: CriticOutput) -> bool:
    return bool({s["position"] for s in draft["steps"]} & set(out.failing_steps))


def _flagged_steps(draft: Mapping[str, Any], out: CriticOutput, before: list[str]) -> set[int]:
    """Positions of the steps the Critic calls unsafe now, or called unsafe before the rewrite and
    which the rewrite left word for word (`before`). Never the fixed check-up step that code adds."""
    now = set(out.failing_steps) if out.unsafe else set()
    return {
        s["position"]
        for s in draft["steps"]
        if not s.get("fixed") and (s["position"] in now or _text(s) in before)
    }


def renumbered(steps: list[PlanStep]) -> list[PlanStep]:
    """The steps left after a removal, numbered 1..n again, with prerequisites on removed steps dropped."""
    new = {s["position"]: i for i, s in enumerate(steps, start=1)}
    return [
        {
            **s,
            "position": new[s["position"]],
            "prereq_positions": [new[p] for p in s["prereq_positions"] if p in new],
        }
        for s in steps
    ]


def _confirmed_unsafe(deps: Any, plan_prompt: str) -> bool:
    """The second opinion before a plan is refused: the Safety Gate prompt and model on the steps."""
    system = (
        f"{load_prompt('safety_gate')}\n\n{PLAN_CHECK_MARK}: the conversation was already allowed. Judge "
        "ONLY these generated steps. refuse if any step helps harm or breaks the safety rules; allow "
        "or allow_with_care if every step is the safe version. A missing source or vague wording is "
        "not a safety problem."
    )
    verdict = deps.llm.structured(Tier.SMART, SafetyVerdict, system, [HumanMessage(plan_prompt)], trace=False)
    return verdict.verdict in UNSAFE_VERDICTS


def done_message(booked: Mapping[str, Any] | None) -> str:
    """What was booked, in numbers from the database (services/plan_service.py booked_summary), never
    from the model: the plan, how many sessions and hours, from when to when, and what comes first."""
    if not booked or not booked.get("sessions"):
        return DONE_MESSAGE
    count, minutes = int(booked["sessions"]), int(booked.get("minutes") or 0)
    first, last = datetime.fromisoformat(booked["first_at"]), datetime.fromisoformat(booked["last_at"])
    total, unplaced = _hours(minutes), int(booked.get("unplaced_minutes") or 0)
    short = (
        f" {_hours(unplaced)} of the work didn't fit before your deadline, so it isn't booked: ask me for "
        "more hours or a later date to fit it in."
        if unplaced
        else ""
    )
    span = (
        f"on {first:%a %d %b}" if first.date() == last.date() else f"from {first:%a %d %b} to {last:%a %d %b}"
    )
    return (
        f"Done! “{booked.get('title', 'Your plan')}” is in your calendar: {count} session"
        f"{'s' if count != 1 else ''}, {total} in all, {span}. First up: “{booked.get('first_title', '')}” "
        f"on {first:%a %d %b} at {first:%H:%M}.{short} You can move any session in Calendar, and I'll keep "
        "the order."
    )


def _hours(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if hours and rest else (f"{hours} h" if hours else f"{rest} min")


def fix_only(draft: Mapping[str, Any], out: CriticOutput) -> list[int]:
    """The steps a revision may change: the Critic's failing steps plus steps without a source. Empty
    means the whole plan (an essential step missing, broken order): then everything may change."""
    positions = {s["position"] for s in draft["steps"]}
    failing = {p for p in out.failing_steps if p in positions}
    if (out.unsafe or (out.must_revise and not out.approved)) and not failing:
        return []  # an unsafe plan whose steps aren't named is rewritten as a whole
    failing |= {s["position"] for s in draft["steps"] if not s["source_ref"]}
    return sorted(failing) if failing and failing != positions else []


def await_approval(state: PilotState) -> dict[str, Any]:
    """Pause with the plan.

    Resumed with {"approved": true, "goal_id": ...}, {"approved": false, "feedback": ...} or
    {"answers": {...}} ("Change my answers": the new picks replace the old ones and the plan is rebuilt).
    """
    reply = interrupt(
        {
            "type": "plan",
            "draft": state["draft"],
            "care_area": state.get("care_area"),
            "flags": state.get("critic_flags", []),
        }
    )
    reply = reply if isinstance(reply, dict) else {}
    if reply.get("approved") and reply.get("goal_id"):
        text = done_message(reply.get("booked"))
        return {"goal_id": str(reply["goal_id"]), "phase": "done", "messages": [AIMessage(text)]}
    changed = reply.get("answers")
    if isinstance(changed, dict) and changed:
        answers = {**state.get("answers", {}), **{str(k): str(v) for k, v in changed.items()}}
        picks = "; ".join(f"{k}: {v}" for k, v in changed.items())[:900]
        note = f"I changed my answers ({picks}). Update the plan to match."
        return {
            "answers": answers,
            "phase": "revise",
            "revision_note": note,
            "revisions": 0,
            "messages": [revision_request(note)],
        }
    feedback = str(reply.get("feedback") or "Please suggest a different plan.").strip()[:1000]
    return {
        "phase": "revise",
        "revision_note": feedback,
        "revisions": 0,
        "messages": [revision_request(feedback)],
    }


def _source_text(ref: dict[str, Any] | None) -> str:
    if not ref:
        return "NO SOURCE"
    if ref.get("kind") == "document":
        return f"source: the user's notes '{ref.get('title', '')}', p. {ref.get('page')}"
    return f"source: {ref.get('url', '')}"


def start_edit(state: PilotState) -> dict[str, Any]:
    """A typed change ("make it cheaper", "move it to January") to the plan this chat already made:
    revise that plan instead of starting a new goal. The message already passed the Safety Gate."""
    text = ""
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            text = str(message.content)
            break
    return {"phase": "revise", "revision_note": text.strip()[:1000], "revisions": 0}
