"""
effort_estimator.py — Turns a step's size and the user's level into minutes of work.

Called by: agents/curriculum_agent.py (after the model has listed the steps)
Calls:     nothing (pure function)
Tested in: tests/unit/skills/test_effort_estimator.py

How the split works: the model only chooses a SIZE label for each step ("small", "medium",
"large"), which is a judgement it is good at. This file turns that label into minutes with
fixed, tested numbers, so the same step always gets the same estimate, and the estimate gets
better over time through the user's calibration factor (actual time / estimated time).
"""

from __future__ import annotations

from enum import StrEnum


class StepSize(StrEnum):
    SMALL = "small"  # e.g. "Set up an OpenAI API key"
    MEDIUM = "medium"  # e.g. "Learn embeddings and try them"
    LARGE = "large"  # e.g. "Build the retrieval pipeline"


class SkillLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


BASE_MINUTES = {StepSize.SMALL: 60, StepSize.MEDIUM: 180, StepSize.LARGE: 360}
LEVEL_MULTIPLIER = {SkillLevel.BEGINNER: 1.5, SkillLevel.INTERMEDIATE: 1.0, SkillLevel.ADVANCED: 0.7}

# A user's calibration factor is kept inside these limits so one odd week can't wreck estimates.
MIN_CALIBRATION = 0.5
MAX_CALIBRATION = 2.0
ROUND_TO_MINUTES = 15


def round_to_quarter_hour(minutes: float) -> int:
    """Round to the nearest 15 minutes, never below 15."""
    rounded = int(round(minutes / ROUND_TO_MINUTES) * ROUND_TO_MINUTES)
    return max(rounded, ROUND_TO_MINUTES)


def clamp_calibration(factor: float) -> float:
    """Keep the user's actual/estimated ratio between 0.5 and 2.0."""
    return min(max(factor, MIN_CALIBRATION), MAX_CALIBRATION)


def estimate_step_minutes(
    size: StepSize,
    level: SkillLevel,
    calibration: float = 1.0,
) -> int:
    """Minutes for one step = base size x level x the user's calibration, rounded to 15 min."""
    raw = BASE_MINUTES[size] * LEVEL_MULTIPLIER[level] * clamp_calibration(calibration)
    return round_to_quarter_hour(raw)


# Trip and stay preparation is errands (book, check, pack), not study: minutes whatever the skill level.
ERRAND_MINUTES = {StepSize.SMALL: 15, StepSize.MEDIUM: 30, StepSize.LARGE: 60}


def errand_minutes(size: StepSize) -> int:
    """Minutes for one trip errand ("Book the hotel" = 15 to 30, a visa application up to 60)."""
    return ERRAND_MINUTES[size]


def calibration_from_history(estimated_minutes: list[int], actual_minutes: list[int]) -> float:
    """Ratio of total actual to total estimated time for past sessions; 1.0 if there is no history."""
    if len(estimated_minutes) != len(actual_minutes):
        raise ValueError("estimated_minutes and actual_minutes must be the same length")
    total_estimated = sum(estimated_minutes)
    if total_estimated == 0:
        return 1.0
    return clamp_calibration(sum(actual_minutes) / total_estimated)
