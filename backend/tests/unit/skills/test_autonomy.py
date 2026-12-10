"""
test_autonomy.py — Autopilot applies only small moves; assistant and co-pilot always ask.

Called by: pytest
Calls:     app/skills/autonomy.py
Tested in: (this file)
"""

from __future__ import annotations

import pytest

from app.skills.autonomy import Decision, approval_mode_for, decide


@pytest.mark.parametrize(
    ("autonomy", "moved", "decision"),
    [
        ("autopilot", [15, 30], Decision.APPLY),
        ("autopilot", [30, 31], Decision.PROPOSE),  # one big move: the user decides
        ("copilot", [15], Decision.PROPOSE),
        ("assistant", [15], Decision.PROPOSE),
        ("assistant", [], Decision.APPLY),  # nothing moves: nothing to decide
    ],
)
def test_decide(autonomy: str, moved: list[int], decision: Decision) -> None:
    assert decide(autonomy, moved) == decision


def test_old_approval_mode_follows_autonomy() -> None:
    assert approval_mode_for("autopilot") == "auto"
    assert approval_mode_for("copilot") == "ask" and approval_mode_for("assistant") == "ask"
