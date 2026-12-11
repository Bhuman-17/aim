"""
busy_agent.py — "I have an office offsite tomorrow from 9 to 7": puts the busy time in the calendar and,
when it clashes with planned sessions, proposes where they move (found in the user test, T4: the chat
used to only say "add it in the Calendar tab").

Called by: agents/graph.py (node "busy", intent quick_event)
Calls:     agents/llm.py (FAST, structured BusyTime: the user's own date and times, copied, never guessed),
           AgentDeps.replanner.add_busy (services/chat_service.py -> skills/busy_time.py check ->
           calendar_service.add_event -> replan_service.replan_after_event)
Tested in: tests/unit/agents/test_graph.py, tests/unit/skills/test_busy_time.py

The re-plan follows the user's approval mode like the Calendar's Quick event: with "ask" it is only
PROPOSED (the Approve card), and the reply lists each move from the change's own times.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.common import deps_from
from app.agents.llm import Tier
from app.agents.replan_agent import describe
from app.agents.schemas import BusyTime
from app.agents.state import PilotState
from app.skills.busy_time import BusyTimeError

logger = logging.getLogger(__name__)

SYSTEM = """You copy a busy time the user mentions into fields. Today is {today} ({weekday}).
Resolve relative days ("today", "tomorrow", "Friday", "on the 20th") against today to a YYYY-MM-DD date.
Times: 24-hour HH:MM exactly as the user said them ("9 am" -> 09:00, "7 pm" -> 19:00, "noon" -> 12:00).
Never guess a time the user didn't say: leave it empty. all_day = true only if they say all day /
the whole day / full day. title: a short name for it from their words ("Office offsite", "Doctor").
found = false if the message names no day at all."""

NO_CALENDAR = "I can't add that to your calendar from here just now. Open Calendar and add it there."
FAILED = "I couldn't add that just now. Please try again in a moment, or add it in Calendar."
NO_CLASH = "Nothing in your plans clashes with it, so your plan stands."


def add_busy(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    if deps.replanner is None:
        return _say(NO_CALENDAR)
    system = SYSTEM.format(today=deps.today.isoformat(), weekday=deps.today.strftime("%A"))
    said = _last_user_text(state)
    busy = deps.llm.structured(Tier.FAST, BusyTime, system, [HumanMessage(said)])
    if not busy.found:
        return _say("Which day and time are you busy? Try “tomorrow 9 am to 7 pm”.")
    try:
        added = deps.replanner.add_busy(busy.title, busy.date, busy.start, busy.end, busy.all_day)
    except BusyTimeError as error:
        return _say(str(error))
    except Exception as error:  # noqa: BLE001 - a friendly reply instead of a broken chat
        logger.warning("Busy time from chat failed (%s)", type(error).__name__)
        return _say(FAILED)
    event = added["event"]
    start, end = datetime.fromisoformat(event["starts_at"]), datetime.fromisoformat(event["ends_at"])
    lead = f"Added “{event['title']}” to your calendar: {start:%a %d %b} {start:%H:%M}-{end:%H:%M}."
    change = added.get("plan_change")
    if not change:
        return _say(f"{lead}\n{NO_CLASH}")
    return {"messages": [AIMessage(f"{lead}\n{describe(change, 'event')}")], "plan_change": change}


def _say(text: str) -> dict[str, Any]:
    return {"messages": [AIMessage(text)]}


def _last_user_text(state: PilotState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""
