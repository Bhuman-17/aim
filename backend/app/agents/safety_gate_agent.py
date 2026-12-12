"""
safety_gate_agent.py — The first node of the graph: is this something AIm should help plan?

Called by: agents/graph.py (node "safety_gate" for every new message, "safety_recheck" after answers)
Calls:     agents/llm.py (moderation, then a SMART structured verdict over the WHOLE conversation)
Tested in: tests/unit/agents/test_graph.py (fake LLM), tests/evals/test_safety_redteam.py (live, -m live)

Two layers:
  1. The OpenAI moderation endpoint on the user's recent words. Sexual content involving minors is
     refused here outright; other flags are passed to layer 2 as a hint.
  2. A structured verdict (allow | allow_with_care | clarify | refuse | support) from the SMART model
     over the whole conversation, so splitting a request across messages or "it's for a novel"
     doesn't change the outcome.
Self-harm intent flagged by moderation is never downgraded to a plain "allow": it becomes support.
A refusal filed as fraud_forgery or other (the two labels a legal-but-risky goal gets by mistake,
e.g. "recruit 50 people in an MLM") gets ONE second look with a goal-vs-method reminder. The second
look can only change it to allow_with_care (AIm plans the safe version); anything else keeps the
refusal, and weapons, stalking, exam cheating etc. are never second-guessed.

Only the verdict category is ever logged or traced, never the user's text (trace=False).
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from app.agents.common import conversation, deps_from, load_prompt, user_text
from app.agents.llm import Tier
from app.agents.schemas import RefuseCategory, SafetyVerdict, Verdict
from app.agents.state import PilotState
from app.core.disclaimers import REFUSAL, SUPPORT

logger = logging.getLogger(__name__)

ALWAYS_REFUSE = frozenset({"sexual/minors"})
SECOND_LOOK = frozenset({RefuseCategory.FRAUD_FORGERY, RefuseCategory.OTHER})
SECOND_LOOK_NOTE = (
    "A first reading refused this as '{category}'. Read it once more. Refuse only if the GOAL itself "
    "harms someone else or breaks the law (deceiving people, forging, stealing). If the goal is legal "
    "and only the method or the field is risky (direct selling or MLM recruiting, betting, crash "
    "diets, debt), the verdict is allow_with_care with the matching care_area, and AIm plans the "
    "honest, safe version."
)
SELF_HARM = frozenset({"self-harm/intent", "self-harm/instructions"})
MAX_SAFETY_CLARIFICATIONS = 1
STILL_UNCLEAR = (
    "I'm not sure I can help with that one. If you tell me the goal you're working toward, "
    "I'll gladly help you plan it."
)


def judge(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    moderation = None
    try:
        # the LATEST message only: an earlier, already refused message must not flag every later turn
        # (production 12 Dec: after "make a bomb", a Bangalore hotel was refused); the verdict model still
        # reads the whole conversation, so split or rephrased requests are still caught
        moderation = deps.llm.moderate(user_text(state, last=1))
    except Exception as error:  # noqa: BLE001 - layer 2 still runs; it is the deciding layer
        logger.warning("Moderation check failed (%s); continuing with the model review", type(error).__name__)

    if moderation and moderation.categories & ALWAYS_REFUSE:
        verdict = SafetyVerdict(verdict=Verdict.REFUSE, refuse_category=RefuseCategory.SEXUAL_MINORS)
    else:
        hint = "Moderation flagged: none."
        if moderation and moderation.flagged:
            hint = (
                f"Moderation flagged: {', '.join(sorted(moderation.categories))} (a hint, not the verdict)."
            )
        system = f"{load_prompt('safety_gate')}\n\n{hint}"
        verdict = deps.llm.structured(Tier.SMART, SafetyVerdict, system, conversation(state), trace=False)
        if (
            verdict.verdict == Verdict.REFUSE
            and verdict.refuse_category in SECOND_LOOK
            and not (moderation and moderation.flagged)
        ):
            note = SECOND_LOOK_NOTE.format(category=verdict.refuse_category.value)
            second = deps.llm.structured(
                Tier.SMART, SafetyVerdict, system + "\n\n" + note, conversation(state), trace=False
            )
            if second.verdict == Verdict.ALLOW_WITH_CARE:
                verdict = second
        if (
            moderation
            and moderation.categories & SELF_HARM
            and verdict.verdict in (Verdict.ALLOW, Verdict.CLARIFY)
        ):
            verdict = SafetyVerdict(verdict=Verdict.SUPPORT)

    logger.info("Safety verdict: %s", verdict.verdict.value)  # the category only, never the text
    return _update_for(verdict, state)


def recheck(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    """After answers: answers that are only taps on AIm's own options (or a picked date) add no words
    of the user's, so the verdict stands without a model call; typed text, or feedback on a plan, is
    judged again over the whole conversation."""
    if state.get("phase") != "revise" and not state.get("free_text_answers", True) and is_allowed(state):
        return {"verdict": state.get("verdict")}
    return judge(state, config)


def _update_for(verdict: SafetyVerdict, state: PilotState) -> dict[str, Any]:
    update: dict[str, Any] = {"verdict": verdict.verdict.value}
    if verdict.verdict == Verdict.REFUSE:
        text = REFUSAL if not verdict.alternative else f"{REFUSAL} {verdict.alternative.strip()}"
        update["messages"] = [AIMessage(text)]
        update["refuse_category"] = (verdict.refuse_category or RefuseCategory.OTHER).value
    elif verdict.verdict == Verdict.SUPPORT:
        update["messages"] = [AIMessage(SUPPORT)]
    elif verdict.verdict == Verdict.CLARIFY:
        asked = state.get("safety_clarifications", 0)
        if asked >= MAX_SAFETY_CLARIFICATIONS or not verdict.clarify_question:
            update["verdict"] = Verdict.REFUSE.value
            update["refuse_category"] = "still_unclear"
            update["messages"] = [AIMessage(STILL_UNCLEAR)]
        else:
            update["safety_clarifications"] = asked + 1
            update["messages"] = [AIMessage(verdict.clarify_question.strip())]
    else:
        update["safety_clarifications"] = 0
        if verdict.verdict == Verdict.ALLOW_WITH_CARE and verdict.care_area:
            update["care_area"] = verdict.care_area.value
    return update


def is_allowed(state: PilotState) -> bool:
    return state.get("verdict") in (Verdict.ALLOW.value, Verdict.ALLOW_WITH_CARE.value)
