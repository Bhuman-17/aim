"""test_crew.py — The crew is three agents in order (analyst -> designer -> guardian), the guardian
carries AIm's rules and writes the report; no model is called."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from crewai import LLM, Process

from improvement_crew.crew import AIM_RULES, build_crew
from improvement_crew.main import report_path


def test_three_agents_in_order_and_the_guardian_writes_the_report(tmp_path: Path) -> None:
    out = tmp_path / "report.md"
    crew = build_crew(LLM(model="gpt-5-mini", api_key="test-not-used"), str(out))
    assert [a.role for a in crew.agents] == ["Quality analyst for AIm, an AI planner", "Fix designer", "Guardian of AIm's rules"]
    assert crew.process == Process.sequential
    guard = crew.tasks[-1]
    assert guard.output_file == str(out)
    assert "never invents numbers" in guard.description and AIM_RULES in guard.description
    assert {t.name for t in crew.agents[0].tools} == {
        "Read the SLO table of the latest evaluation run",
        "Read the failing evaluation items",
        "Read the safety red-team summary",
        "Read the known bugs list",
    }
    assert crew.agents[1].tools == [] and crew.agents[2].tools == []  # only the analyst reads files


def test_report_name_has_the_date(tmp_path: Path) -> None:
    assert report_path(date(2026, 12, 11), tmp_path) == tmp_path / "improvement-2026-12-11.md"
