"""Tests for skills/effort_estimator.py, skills/priority_score.py, skills/time_block.py and skills/registry.py."""

from datetime import date, datetime

import pytest

from app.skills.effort_estimator import SkillLevel, StepSize, calibration_from_history, estimate_step_minutes
from app.skills.priority_score import Importance, Priority, calculate_priority_score
from app.skills.registry import SKILLS, skills_for_agent
from app.skills.time_block import TimeBlock, merge_blocks

TODAY = date(2026, 12, 3)


def test_estimates_scale_with_level_and_round_to_15():
    assert estimate_step_minutes(StepSize.MEDIUM, SkillLevel.INTERMEDIATE) == 180
    assert estimate_step_minutes(StepSize.MEDIUM, SkillLevel.BEGINNER) == 270
    assert estimate_step_minutes(StepSize.SMALL, SkillLevel.ADVANCED) == 45  # 42 -> 45


def test_calibration_is_clamped():
    assert calibration_from_history([60, 60], [90, 90]) == 1.5
    assert calibration_from_history([60], [600]) == 2.0
    assert calibration_from_history([], []) == 1.0
    assert estimate_step_minutes(StepSize.SMALL, SkillLevel.INTERMEDIATE, calibration=10) == 120


def test_priority_score_examples():
    assert calculate_priority_score(date(2026, 12, 4), Priority.HIGH, Importance.CRITICAL, TODAY) == 100
    assert calculate_priority_score(date(2027, 3, 1), Priority.LOW, Importance.FLEXIBLE, TODAY) == 25
    assert calculate_priority_score(date(2026, 11, 1), Priority.MEDIUM, Importance.NORMAL, TODAY) == 80


def test_time_block_rules():
    a = TimeBlock(datetime(2026, 12, 7, 9), datetime(2026, 12, 7, 10))
    b = TimeBlock(datetime(2026, 12, 7, 10), datetime(2026, 12, 7, 11))
    assert not a.overlaps(b)  # touching is not overlapping
    assert merge_blocks([b, a]) == [TimeBlock(a.start, b.end)]
    with pytest.raises(ValueError):
        TimeBlock(a.end, a.start)


def test_registry_limits_skills_per_agent():
    assert "conflict-checker" in SKILLS
    assert {s.name for s in skills_for_agent("replanner")} >= {"conflict-checker", "scheduler"}
    assert "conflict-checker" not in {s.name for s in skills_for_agent("curriculum")}
