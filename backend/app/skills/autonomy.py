"""
autonomy.py — Decides whether AIm may apply a re-plan by itself, from the user's autonomy level.

Called by: services/replan_service.py (after the replanner has worked out the new times)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_autonomy.py

  assistant  AIm suggests; every move waits for the user's tap.
  copilot    (default) AIm prepares the change; every move waits for one tap to approve.
  autopilot  AIm applies the change itself ONLY when every session it moves is 30 minutes or less;
             anything bigger waits for the user like co-pilot. An applied change always has Undo
             and a notification (services/replan_service.py).
A change that moves nothing (only pinned sessions clash) has nothing to decide and is applied.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum

AUTOPILOT_MAX_MINUTES = 30


class Autonomy(StrEnum):
    ASSISTANT = "assistant"
    COPILOT = "copilot"
    AUTOPILOT = "autopilot"


class Decision(StrEnum):
    APPLY = "apply"  # applied now (Undo stays available)
    PROPOSE = "propose"  # waits for the user


def decide(autonomy: str, moved_minutes: Iterable[int]) -> Decision:
    """`moved_minutes`: the length of every session the change would move."""
    moved = list(moved_minutes)
    if not moved:
        return Decision.APPLY
    if autonomy == Autonomy.AUTOPILOT and all(m <= AUTOPILOT_MAX_MINUTES for m in moved):
        return Decision.APPLY
    return Decision.PROPOSE


def approval_mode_for(autonomy: str) -> str:
    """The old `approval_mode` value kept in step for the previous app version."""
    return "auto" if autonomy == Autonomy.AUTOPILOT else "ask"
