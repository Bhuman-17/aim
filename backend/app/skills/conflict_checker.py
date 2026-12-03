"""
conflict_checker.py — Finds which planned sessions a new or moved event clashes with.

Called by: services/calendar_service.py (every time an event is added, moved or resized)
Calls:     skills/time_block.py
Tested in: tests/unit/skills/test_conflict_checker.py

Only the sessions returned here are moved by the re-planner; everything else stays put.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.skills.time_block import TimeBlock

# Events shorter than this shorten a clashing session instead of moving it.
SHORTEN_INSTEAD_OF_MOVE_MINUTES = 20


@dataclass(frozen=True)
class PlannedSession:
    """A booked block of work for one step. `is_flexible` is False for sessions the user pinned."""

    session_id: str
    step_id: str
    block: TimeBlock
    is_flexible: bool = True


@dataclass(frozen=True)
class Conflict:
    session: PlannedSession
    action: str  # "move", "shorten", or "keep" (pinned sessions are never moved automatically)
    minutes_done: int = 0  # set when the session was already in progress


def find_conflicts(
    event: TimeBlock,
    sessions: list[PlannedSession],
    now: datetime,
) -> list[Conflict]:
    """Return one Conflict per session that overlaps `event`, with what should happen to it."""
    conflicts: list[Conflict] = []
    for session in sessions:
        if not session.block.overlaps(event):
            continue
        conflicts.append(
            Conflict(
                session=session,
                action=_decide_action(event, session),
                minutes_done=_minutes_done(session, event, now),
            )
        )
    return conflicts


def _decide_action(event: TimeBlock, session: PlannedSession) -> str:
    if not session.is_flexible:
        return "keep"
    if event.minutes < SHORTEN_INSTEAD_OF_MOVE_MINUTES and session.block.minutes > event.minutes:
        return "shorten"
    return "move"


def _minutes_done(session: PlannedSession, event: TimeBlock, now: datetime) -> int:
    """
    Work done before the interruption, for a session that has already started.

    Example: session 18:00-19:00, it is now 18:25, user adds "busy now" from 18:25.
    The interruption point is 18:25, so 25 minutes are saved as done and only 35 are re-booked.
    A session that has not started yet (start >= now) has 0 minutes done.
    """
    if session.block.start >= now:
        return 0
    interrupted_at = min(event.start, session.block.end)
    return max(int((interrupted_at - session.block.start).total_seconds() // 60), 0)
