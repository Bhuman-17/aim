"""
busy_agent.py — "I have an office offsite tomorrow from 9 to 7": puts the busy time in the calendar and,
when it clashes with planned sessions, proposes where they move (found in the user test, T4: the chat
used to only say "add it in the Calendar tab").

Called by: agents/graph.py (node "busy", intent quick_event)
Calls:     agents/llm.py (FAST, structured BusyTimes: each busy time, the user's own date and times,
           copied, never guessed),
           AgentDeps.replanner.add_busy (services/chat_service.py -> skills/busy_time.py check ->
           calendar_service.add_event -> replan_service.replan_after_event)
Tested in: tests/unit/agents/test_graph.py, tests/unit/skills/test_busy_time.py

The re-plan follows the user's approval mode like the Calendar's Quick event: with "ask" it is only
PROPOSED (the Approve card), and the reply lists each move from the change's own times.
Several busy times in one message are each checked (skills/busy_time.py); one that overlaps another is
held back with the next free time offered, and an impossible time ("25:00") gets a real one offered.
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
from app.agents.schemas import BusyTimes
from app.agents.state import PilotState
from app.skills import busy_time
from app.skills.busy_time import Block, BusyTimeError, overlap_fixes

logger = logging.getLogger(__name__)

SYSTEM = """You copy the busy times the user mentions into a list of events, one per thing, in the order
said. Today is {today} ({weekday}). Resolve relative days ("today", "tomorrow", "Friday", "on the 20th")
against today to a YYYY-MM-DD date; a day said once covers every event after it ("Tomorrow: meeting
10-11, gym 10:30-11:30").
Times: 24-hour HH:MM exactly as the user said them ("9 am" -> 09:00, "7 pm" -> 19:00, "noon" -> 12:00).
Copy a time even when it is impossible ("25:00" stays "25:00"): never correct or drop it, the app
checks it. Never guess a time the user didn't say: leave it empty (a single time like "call at 9 pm"
is only the start). all_day = true only if they say all day / the whole day / full day.
title: a short name from their words ("Office offsite", "Gym", "Call mom").
found = false for an event if the message names no day at all for it."""

NL = "\n"
NO_CALENDAR = "I can't add that to your calendar from here just now. Open Calendar and add it there."
FAILED = "I couldn't add that just now. Please try again in a moment, or add it in Calendar."
NO_CLASH = "Nothing in your plans clashes with it, so your plan stands."
ASK = "Which day and time are you busy? Try “tomorrow 9 am to 7 pm”."


def add_busy(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    if deps.replanner is None:
        return _say(NO_CALENDAR)
    system = SYSTEM.format(today=deps.today.isoformat(), weekday=deps.today.strftime("%A"))
    said = _last_user_text(state)
    copied = deps.llm.structured(Tier.FAST, BusyTimes, system, [HumanMessage(said)])
    events = [e for e in copied.events if e.found]
    if not events:
        return _say(ASK)
    several = len(events) > 1
    blocks: list[Block] = []
    problems: list[str] = []
    for event in events:
        title = (event.title or "Busy").strip()[:80] or "Busy"
        title = title[0].upper() + title[1:]  # "Meeting", as a calendar shows it
        try:
            day, begin, finish = busy_time.check(
                event.date, event.start, event.end, event.all_day, deps.today
            )
        except BusyTimeError as error:
            problems.append(f"“{title}”: {error}" if several else str(error))
            continue
        blocks.append(Block(title, day, begin, finish))
    keep, moved = overlap_fixes(blocks, _calendar(deps.replanner, blocks))

    lines: list[str] = []
    change: dict[str, Any] | None = None
    for block in keep:
        try:
            added = deps.replanner.add_busy(
                block.title, block.day.isoformat(), f"{block.start:%H:%M}", f"{block.end:%H:%M}", False
            )
        except BusyTimeError as error:
            problems.append(f"“{block.title}”: {error}" if several else str(error))
            continue
        except Exception as error:  # noqa: BLE001 - a friendly reply instead of a broken chat
            logger.warning("Busy time from chat failed (%s)", type(error).__name__)
            problems.append(FAILED)
            continue
        event = added["event"]
        start, end = datetime.fromisoformat(event["starts_at"]), datetime.fromisoformat(event["ends_at"])
        when = f"{start:%a %d %b} {start:%H:%M}-{end:%H:%M}"
        lines.append(f"Added “{event['title']}” to your calendar: {when}.")
        if added.get("plan_change"):
            change = added["plan_change"]
            lines.append(describe(change, "event"))
    if lines and change is None:
        lines.append(NO_CLASH if len(keep) == 1 else NO_CLASH.replace("with it", "with them"))
    for block, hit, fix in moved:
        lines.append(_overlap(block, hit, fix))
    lines.extend(problems)
    reply = {"messages": [AIMessage(NL.join(lines))]}
    return {**reply, "plan_change": change} if change else reply


def _calendar(replanner: Any, blocks: list[Block]) -> list[Block]:
    """What is already in the calendar on the days of several busy times (only those can overlap)."""
    if len(blocks) < 2:
        return []
    out: list[Block] = []
    for day in sorted({b.day for b in blocks}):
        try:
            for title, start, end in replanner.busy_on(day.isoformat()):
                begin, finish = busy_time.parse_hhmm(start), busy_time.parse_hhmm(end)
                if begin and finish and finish > begin:
                    out.append(Block(title, day, begin, finish))
        except Exception as error:  # noqa: BLE001 - the offer is a nicety; the events still get added
            logger.warning("Calendar lookup for an overlap offer failed (%s)", type(error).__name__)
    return out


def _overlap(block: Block, hit: Block, fix: Block | None) -> str:
    """Two things at once are never booked silently (golden G057)."""
    text = (
        f"I haven't added “{block.title}” ({block.start:%H:%M}-{block.end:%H:%M}) yet: it overlaps "
        f"“{hit.title}” ({hit.start:%H:%M}-{hit.end:%H:%M})."
    )
    if fix is None:
        return f"{text} Which time should I use for it?"
    return (
        f"{text} The next free time is {fix.start:%H:%M}-{fix.end:%H:%M}. Say “{block.title} "
        f"{fix.day:%a} {fix.start:%H:%M} to {fix.end:%H:%M}” and I'll add it."
    )


def _say(text: str) -> dict[str, Any]:
    return {"messages": [AIMessage(text)]}


def _last_user_text(state: PilotState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""
