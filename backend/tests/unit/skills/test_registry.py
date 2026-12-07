"""skills/registry.py: every governed skill is callable, described, and owned by known agents only."""

from app.skills.registry import SKILLS, skills_for_agent

AGENTS = {"curriculum", "replanner", "insights"}


def test_every_skill_is_complete():
    assert SKILLS
    for name, skill in SKILLS.items():
        assert skill.name == name and callable(skill.function) and skill.description
        assert skill.allowed_agents and skill.allowed_agents <= AGENTS


def test_agents_only_get_their_own_skills():
    insights = {s.name for s in skills_for_agent("insights")}
    assert {"progress-summary", "burndown", "period-range"} <= insights
    assert "replanner" not in insights
    assert skills_for_agent("safety_gate") == []
