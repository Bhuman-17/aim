"""
replan_agent.py — "I'm sick today, clear everything" / "I missed two days, what now?": asks the
re-planner for new times and says, in plain words, what would move where.

Called by: agents/graph.py (node "replan", intent replan)
Calls:     AgentDeps.replanner (services/chat_service.py ChatReplanner -> services/replan_service.py
           clear_today / clear_days / respread_missed -> skills/replanner.py),
           skills/days_off.py (which days "sick Tue–Wed" means)
Tested in: tests/unit/agents/test_graph.py

No model call: the times come from the replanner skill and the reply is written by code, so nothing
is invented. With approval_mode "ask" (Assistant / Co-pilot) the change is only PROPOSED: the reply
lists the moves and the chat shows the Approve card (event "plan_change"); Autopilot may apply small
moves at once, and the reply says so (Undo is in Calendar). Work that no longer fits before its
deadline is named, and the goal is called at risk.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from app.agents.common import deps_from
from app.agents.state import PilotState
from app.skills.days_off import days_off, separate_days, unclear_days

logger = logging.getLogger(__name__)

NO_REPLANNER = "I can't change your calendar from here just now. Open Calendar to move sessions yourself."
FAILED = "I couldn't work out new times just now. Please try again in a moment, or move sessions in Calendar."
NOTHING_TODAY = "Nothing else is planned for today, so there's nothing to move."
NOTHING_MISSED = (
    "I don't see any missed sessions in the last week, so your plan stands. If you skipped one, mark it "
    "as missed in Calendar and I'll find new time for it."
)
WHICH_DAYS = (
    "Which days should I clear? Tell me the first and the last one, like “Tue to Thu” or “3 to 5 Jan”, "
    "and I'll find new times for everything on them."
)
REST = "Rest well."
UNWELL_WORDS = ("sick", "ill", "unwell", "fever", "not feeling well", "migraine", "injured")


def replan(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    kind = state.get("replan_kind") or "clear_today"
    said = _last_user_text(state).lower()
    unwell = any(w in said for w in UNWELL_WORDS)
    if deps.replanner is None:
        return _say(NO_REPLANNER)
    try:
        days = days_off(said, deps.today) if kind != "missed" else None
        apart = separate_days(said, deps.today) if kind != "missed" and days is None else ()
        if apart:
            days = (apart[0], apart[-1])
        elif kind != "missed" and days is None and unclear_days(said):
            return _say(WHICH_DAYS)  # never clear a day the user didn't mean (reviewer round 2)
        if days and days != (deps.today, deps.today):
            kind = "days"
            change = deps.replanner.clear_days(
                days[0].isoformat(), days[1].isoformat(), [d.isoformat() for d in apart] or None
            )
        elif kind == "missed":
            change = deps.replanner.respread_missed()
        else:
            change = deps.replanner.clear_today()
    except Exception as error:  # noqa: BLE001 - a friendly reply instead of a broken chat
        logger.warning("Re-plan from chat failed (%s)", type(error).__name__)
        return _say(FAILED)
    if change is None:
        text = {"missed": NOTHING_MISSED, "days": nothing_on(days, apart)}.get(kind, NOTHING_TODAY)
        return _say(f"{text} {REST}" if unwell else text)
    return {"messages": [AIMessage(describe(change, kind, unwell, days, apart))], "plan_change": change}


def nothing_on(days: tuple[date, date] | None, apart: Sequence[date] = ()) -> str:
    return (
        f"Nothing is planned on {_span(days, apart)}, so there's nothing to move." if days else NOTHING_TODAY
    )


def _span(days: tuple[date, date] | None, apart: Sequence[date] = ()) -> str:
    if apart:
        return ", ".join(f"{d:%a %d %b}" for d in apart[:-1]) + f" and {apart[-1]:%a %d %b}"
    if not days:
        return "today"
    first, last = days
    return f"{first:%a %d %b}" if first == last else f"{first:%a %d %b} to {last:%a %d %b}"


def describe(
    change: dict[str, Any],
    kind: str,
    unwell: bool = False,
    days: tuple[date, date] | None = None,
    apart: Sequence[date] = (),
) -> str:
    """The reply: what moves where (from the change's own times), and whether a deadline is now at risk."""
    items = [i for i in change.get("items", []) if i.get("action") != "keep"]
    applied = change.get("status") == "applied"
    if kind == "missed":
        minutes = sum(_minutes(i["before"]) - int(i.get("minutes_done") or 0) for i in items)
        sessions = f"{len(items)} session{'s' if len(items) != 1 else ''}"
        lead = (
            f"You missed {sessions} ({_duration(minutes)} of work). "
            + ("I've re-spread it" if applied else "Here's where I'd fit it")
            + ", keeping to your daily limit:"
        )
    elif kind == "event":
        lead = "It clashes with your plan. " + (
            "I moved the sessions it covers:" if applied else "Here's how I'd move the sessions it covers:"
        )
    elif kind == "days":
        lead = (
            f"Done: I moved every session on {_span(days, apart)}"
            if applied
            else f"Here's how I'd move every session on {_span(days, apart)}"
        ) + ", to free time after it:"
    else:
        lead = (
            "Done: I moved the rest of today's sessions"
            if applied
            else "Here's how I'd move the rest of today's sessions"
        ) + ":"
    lines = [lead]
    for item in items:
        new = ", ".join(_when(r) for r in item.get("new") or []) or "no free time before the deadline"
        lines.append(f"- {item['title']}: {_when(item['before'])} -> {new}")
    unplaced = [i for i in items if int(i.get("unplaced_minutes") or 0) > 0]
    if unplaced:
        left = sum(int(i["unplaced_minutes"]) for i in unplaced)
        lines.append(
            f"{_duration(left)} didn't fit before the deadline, so this goal is now at risk. You could add "
            "time on a free evening, or move the deadline."
        )
    elif kind == "missed":
        lines.append("Your deadline still works: you're slightly behind, not off track.")
    lines.append(
        "Undo is in Calendar if you change your mind."
        if applied
        else "Nothing changes until you approve: tap “Move them” below, or open Calendar to adjust."
    )
    if unwell and kind != "missed":
        lines.append(REST)
    return "\n".join(lines)


def _when(r: dict[str, str]) -> str:
    start, end = datetime.fromisoformat(r["starts_at"]), datetime.fromisoformat(r["ends_at"])
    return f"{start:%a %d %b} {start:%H:%M}-{end:%H:%M}"


def _minutes(r: dict[str, str]) -> int:
    return int(
        (datetime.fromisoformat(r["ends_at"]) - datetime.fromisoformat(r["starts_at"])).total_seconds() // 60
    )


def _duration(minutes: int) -> str:
    hours, rest = divmod(max(0, minutes), 60)
    if hours and rest:
        return f"{hours} h {rest} min"
    return f"{hours} h" if hours else f"{rest} min"


def _say(text: str) -> dict[str, Any]:
    return {"messages": [AIMessage(text)]}


def _last_user_text(state: PilotState) -> str:
    from langchain_core.messages import HumanMessage

    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""
