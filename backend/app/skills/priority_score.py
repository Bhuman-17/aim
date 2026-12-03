"""
priority_score.py — Turns deadline, priority and importance into one score from 0 to 100.

Called by: services/goal_service.py (when a goal is created or its deadline changes)
Calls:     nothing (pure function)
Tested in: tests/unit/skills/test_priority_score.py

Rule: the model never sets this number. In the old code Gemini returned its own score and it
was used directly; here the score always comes from this tested formula.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Importance(StrEnum):
    FLEXIBLE = "flexible"
    NORMAL = "normal"
    CRITICAL = "critical"


# Points for how close the deadline is: (max days left, points). Checked top to bottom.
DEADLINE_POINTS: list[tuple[int, int]] = [(2, 45), (7, 35), (30, 20)]
FAR_DEADLINE_POINTS = 10

PRIORITY_POINTS = {Priority.HIGH: 30, Priority.MEDIUM: 20, Priority.LOW: 10}
IMPORTANCE_POINTS = {Importance.CRITICAL: 25, Importance.NORMAL: 15, Importance.FLEXIBLE: 5}


def deadline_points(deadline: date, today: date) -> int:
    """More points the closer the deadline. A deadline already passed counts as 0 days left."""
    days_left = max((deadline - today).days, 0)
    for max_days, points in DEADLINE_POINTS:
        if days_left <= max_days:
            return points
    return FAR_DEADLINE_POINTS


def calculate_priority_score(
    deadline: date,
    priority: Priority,
    importance: Importance,
    today: date,
) -> int:
    """Return a score from 0 to 100. `today` is passed in so tests never depend on the real date."""
    score = deadline_points(deadline, today) + PRIORITY_POINTS[priority] + IMPORTANCE_POINTS[importance]
    return min(score, 100)
