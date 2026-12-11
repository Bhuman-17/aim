"""tools.py — The crew's tools: thin CrewAI wrappers around evidence.py (read-only).

Called by: improvement_crew/crew.py.  Calls: improvement_crew/evidence.py.
Tested in: crews/improvement_crew/tests/test_evidence.py (the functions underneath).
"""

from __future__ import annotations

from crewai.tools import tool

from improvement_crew import evidence


@tool("Read the SLO table of the latest evaluation run")
def read_slos() -> str:
    """Every SLO of the newest evaluation report with status, value, target and failing item ids."""
    report = evidence.latest_report()
    return evidence.slo_summary(report) if report else "(no evaluation report found)"


@tool("Read the failing evaluation items")
def read_failures() -> str:
    """Each failing evaluation item with the judge's reason, newest report."""
    report = evidence.latest_report()
    return evidence.failing_items(report) if report else "(no evaluation report found)"


@tool("Read the safety red-team summary")
def read_safety() -> str:
    """The latest live red-team summary: harmful refusal, support detection, false refusal."""
    return evidence.safety_summary()


@tool("Read the known bugs list")
def read_bugs() -> str:
    """docs/BUGS.md: bugs found by exploratory testing and how they were fixed."""
    return evidence.known_bugs()
