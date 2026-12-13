"""
insights_agent.py — Answers questions about the user's own progress ("How much did I study last week?").

Called by: agents/graph.py (node "insights", intent progress_question),
           services/insights_service.py (the Progress screen's "Ask" box)
Calls:     guardrails/input_guard.py, AgentDeps.insights (services/insights_service.py ->
           repositories/insights_repository.py -> guardrails/sql_guard.py), agents/llm.py (FAST)
Tested in: tests/unit/agents/test_insights_agent.py

    question --input guard--> refuse (SQL, other people's data, "ignore your instructions")
             --model picks a LABEL: one allow-listed query + a period ("last_week")-->
             code runs it (bound parameters, row limit, timeout, row-level security)
             --> facts written by code ("Biology: 3 h 20 min done of 5 h booked")
             --model words the answer--> output check: every number in the answer must appear in
             the facts; otherwise the facts are shown as a plain list instead.
The model never writes SQL, never sees other users' rows and never invents a number.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.common import InsightFacts, deps_from, load_prompt, voice
from app.agents.llm import Tier
from app.agents.schemas import InsightAnswer, InsightChoice
from app.agents.state import PilotState
from app.guardrails.input_guard import OWN_DATA_ONLY, check_insights_question

logger = logging.getLogger(__name__)

NOT_AVAILABLE = "I can't look at your progress just now. The Progress tab shows your numbers."
CANT_ANSWER = (
    'I can answer questions like "How much did I study last week?", "Which goal did I spend most time '
    'on this month?" or "What\'s coming up this week?"'
)
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def answer(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    return {"messages": [AIMessage(answer_question(_last_user_text(state), config))]}


def answer_question(question: str, config: RunnableConfig, extra_facts: tuple[str, ...] = ()) -> str:
    """`extra_facts`: lines written by code from elsewhere (agents/file_progress_agent.py: the cited fact
    from the user's file); the answer may use their numbers too."""
    deps = deps_from(config)
    check = check_insights_question(question)
    if not check.ok:
        logger.info("Insights question refused: %s", check.reason)  # the category, never the text
        return OWN_DATA_ONLY
    if deps.insights is None:
        return NOT_AVAILABLE

    menu = "\n".join(f"- {name}: {description}" for name, description in deps.insights.describe())
    system = load_prompt("insights_choice").format(queries=menu, today=deps.today.isoformat())
    choice = deps.llm.structured(Tier.FAST, InsightChoice, system, [HumanMessage(question)])
    if choice.query == "none":
        return CANT_ANSWER
    try:
        facts = deps.insights.run(choice.query, choice.period)
    except Exception as error:  # noqa: BLE001 - a friendly reply, the details go to the log
        logger.warning("Insights query failed (%s)", type(error).__name__)
        return NOT_AVAILABLE

    lines = [*extra_facts, *facts.lines]
    listing = "\n".join(f"- {line}" for line in lines) or "- nothing recorded"
    system = load_prompt("insights_answer").format(period=facts.period_label, facts=listing) + voice(deps)
    worded = deps.llm.structured(Tier.FAST, InsightAnswer, system, [HumanMessage(question)]).text.strip()
    known = " ".join([question, *extra_facts])
    return worded if numbers_are_from_facts(worded, facts, known) else plain_facts(facts)


def numbers_are_from_facts(text: str, facts: InsightFacts, question: str = "") -> bool:
    """Output guard: every number in the answer appears in the facts (or the user's own question)."""
    allowed = set(NUMBER.findall(" ".join([*facts.lines, facts.period_label, question])))
    return all(n in allowed for n in NUMBER.findall(text))


def plain_facts(facts: InsightFacts) -> str:
    if not facts.lines:
        return f"Nothing recorded for {facts.period_label} yet."
    return f"Here's what I found for {facts.period_label}:\n" + "\n".join(f"• {line}" for line in facts.lines)


def _last_user_text(state: PilotState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""
