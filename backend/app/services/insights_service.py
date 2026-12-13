"""
insights_service.py — Runs the Insights agent's chosen query and writes its results as plain facts.

Called by: services/chat_service.py (InsightsRunner in AgentDeps, for the chat's progress questions),
           api/routes/insights_routes.py (POST /api/v1/insights/ask, the Progress screen's Ask box)
Calls:     skills/periods.py (label -> dates), repositories/insights_repository.py (allow-listed
           SQL through guardrails/sql_guard.py), guardrails/input_guard.py,
           agents/safety_gate_agent.py and agents/insights_agent.py, core/usage_limit.py (cost guard)
Tested in: tests/unit/services/test_insights_service.py, tests/integration/test_insights.py

Every number the user reads is written here by code ("3 h 20 min"), from database rows; the model
only words the answer and an output check makes sure it kept those numbers. Each query opens its
own short transaction, so no transaction is open while the model runs.
The Ask box passes the Safety Gate like every chat message.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from langchain_core.messages import HumanMessage

from app.agents import insights_agent, safety_gate_agent
from app.agents.common import AgentDeps, AreaSessions
from app.agents.llm import LlmGateway, MeteredGateway
from app.core.errors import ForbiddenError, ValidationFailedError
from app.core.usage_limit import get_budget
from app.core.user_context import UserContext
from app.guardrails.input_guard import (
    OWN_DATA_ONLY,
    InputRejectedError,
    check_insights_question,
    clean_message,
)
from app.integrations.web_search import WebSearch
from app.repositories import insights_repository, user_repository
from app.services import progress_service
from app.skills import life_areas
from app.skills.periods import LABELS, Period, period_range

OpenContext = Callable[[], AbstractContextManager[UserContext]]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Facts:
    period_label: str
    lines: list[str] = field(default_factory=list)


def percent(part: int, whole: int) -> int:
    """Whole percent, rounded half up (12 of 14 -> 86)."""
    return int(100 * part / whole + 0.5) if whole else 0


def minutes_text(minutes: int) -> str:
    hours, rest = divmod(max(0, int(minutes)), 60)
    if hours and rest:
        return f"{hours} h {rest} min"
    return f"{hours} h" if hours else f"{rest} min"


def facts_for(query: str, rows: list[dict[str, Any]], truncated: bool, tz: Any) -> list[str]:
    """Plain sentences from the rows of one allow-listed query (the numbers the user will read)."""
    lines: list[str] = []
    if query == "time_done":
        row = rows[0] if rows else {}
        if not row.get("sessions_booked"):
            return []
        lines = [
            f"Time done: {minutes_text(row['minutes_done'])} of {minutes_text(row['minutes_booked'])} booked "
            f"({percent(row['minutes_done'], row['minutes_booked'])}%)",
            f"Sessions done: {row['sessions_done']} of {row['sessions_booked']} "
            f"(completion rate {percent(row['sessions_done'], row['sessions_booked'])}%)",
        ]
    elif query == "time_by_goal":
        lines = [
            f"{r['goal']}: {minutes_text(r['minutes_done'])} done "
            f"of {minutes_text(r['minutes_booked'])} booked"
            for r in rows
        ]
    elif query == "time_by_week":
        lines = [
            f"Week of {r['week_of']}: {minutes_text(r['minutes_done'])} done of "
            f"{minutes_text(r['minutes_booked'])} planned"
            + (f" ({percent(r['minutes_done'], r['minutes_booked'])}%)" if r["minutes_booked"] else "")
            for r in rows
        ]
    elif query == "sessions_by_area":
        lines = [
            f"{life_areas.DEFAULT_NAMES[area]}: {done} of {planned} sessions done ({percent(done, planned)}%)"
            for area, (planned, done) in area_totals(rows).items()
        ]
    elif query == "time_by_weekday":
        lines = [f"{r['weekday']}: {minutes_text(r['minutes_done'])} done" for r in rows]
    elif query == "missed_sessions":
        lines = [f"{r['goal']}: {r['missed']} missed, {r['partly_done']} partly done" for r in rows]
    elif query == "steps_status":
        lines = [f"{r['goal']}: {r['steps_finished']} of {r['steps']} steps finished" for r in rows]
    elif query == "upcoming_sessions":
        lines = [
            f"{r['goal']}: {r['sessions']} sessions, {minutes_text(r['minutes'])}, first on "
            f"{_when(r['first_start'], tz)}"
            for r in rows
        ]
    if truncated:
        lines.append(f"(only the first {len(rows)} shown)")
    return lines


def area_totals(rows: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """(planned, done) sessions per life area, in the areas' fixed order, from the per-goal rows of
    "sessions_by_area". A goal without a stored area gets one from its words (skills/life_areas.py)."""
    totals: dict[str, tuple[int, int]] = {}
    for r in rows:
        area = r.get("area") or life_areas.area_for(r.get("domain"), (), r.get("goal"))
        planned, done = totals.get(area, (0, 0))
        totals[area] = (planned + int(r["sessions_planned"]), done + int(r["sessions_done"]))
    return {a: totals[a] for a in life_areas.AREAS if a in totals}


def _when(moment: datetime, tz: Any) -> str:
    local = moment.astimezone(tz)
    return f"{local:%a} {local.day} {local:%b} at {local:%H:%M}"


PACE = "pace"
PACE_DESCRIPTION = (
    "Am I on track / how am I doing / am I behind? Per goal: on track, ahead, slightly behind or at "
    "risk (work done vs time gone), with a fix. Ignores the period."
)


class InsightsRunner:
    """What the Insights agent uses (agents/common.py InsightsLookup): one short transaction per query."""

    def __init__(self, open_ctx: OpenContext) -> None:
        self._open_ctx = open_ctx

    def describe(self) -> list[tuple[str, str]]:
        return [*insights_repository.describe(), (PACE, PACE_DESCRIPTION)]

    def run(self, query: str, period: str) -> Facts:
        label = Period(period)
        if query == PACE:  # not SQL: per goal, work done vs time gone, in words (skills/standing.py)
            with self._open_ctx() as ctx:
                return Facts("your goals so far", progress_service.standings(ctx))
        with self._open_ctx() as ctx:
            start, end = period_range(label, ctx.now())
            result = insights_repository.run_query(ctx.db, query, start, end, ctx.timezone)
            tz = ctx.tz
        return Facts(LABELS[label], facts_for(query, result.rows, result.truncated, tz))

    def area_sessions(self, period: str) -> list[AreaSessions]:
        with self._open_ctx() as ctx:
            start, end = period_range(Period(period), ctx.now())
            result = insights_repository.run_query(ctx.db, "sessions_by_area", start, end, ctx.timezone)
            prefs = user_repository.get_preferences(ctx.db, ctx.user_id)
            renamed = (prefs.area_names if prefs is not None else None) or {}
        return [
            AreaSessions(area, renamed.get(area) or life_areas.DEFAULT_NAMES[area], planned, done)
            for area, (planned, done) in area_totals(result.rows).items()
        ]


def ask(
    open_ctx: OpenContext,
    question: str,
    gateway: Callable[[], LlmGateway] | None = None,
    search: Callable[[], WebSearch] | None = None,
) -> str:
    """The Progress screen's Ask box: input guard (incl. the SQL / other-people check) -> Safety Gate ->
    Insights agent. Returns the reply."""
    if gateway is None or search is None:
        from app.services import chat_service  # the same model + search setup as the chat (lazy: no cycle)

        gateway = gateway or chat_service.default_gateway
        search = search or chat_service.default_search
    try:
        text = clean_message(question)
    except InputRejectedError as error:
        raise ValidationFailedError(str(error)) from error
    check = check_insights_question(text)  # SQL or other people's data: refused before any model call
    if not check.ok:
        logger.info("Insights question refused: %s", check.reason)  # the category, never the text
        raise ValidationFailedError(OWN_DATA_ONLY)
    with open_ctx() as ctx:  # short: consent and today's date only
        user = user_repository.get_user(ctx.db, ctx.user_id)
        if user is None or user.terms_accepted_at is None:
            raise ForbiddenError("Please read and accept how AIm works first.")
        today = ctx.now().date()
        user_id = ctx.user_id
    budget = get_budget()
    budget.check(user_id)  # the cost guard: a friendly 429 before any model call
    deps = AgentDeps(
        llm=MeteredGateway(gateway(), budget, user_id),
        search=search(),
        today=today,
        insights=InsightsRunner(open_ctx),
    )
    config: Any = {"configurable": {"deps": deps}}
    state: Any = {"messages": [HumanMessage(text)]}
    verdict = safety_gate_agent.judge(state, config)
    if not safety_gate_agent.is_allowed(verdict):  # type: ignore[arg-type]  # a partial state update
        return str(verdict["messages"][-1].content)
    return insights_agent.answer_question(text, config)
