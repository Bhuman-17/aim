"""crew.py — AIm's Improvement Crew: three CrewAI agents that turn evaluation results into a short,
safe list of fixes for a person to review. The crew only READS evidence and WRITES a markdown report;
it never edits code, prompts or data.

  1. Quality analyst   reads the SLO table, the failing items, the red-team summary and the bugs list;
                       names the 3 weakest areas with the items that show them.
  2. Fix designer      proposes at most 5 concrete changes (which file or prompt, what to change, which
                       SLO it should move, how to check it), smallest change first.
  3. Guardian          removes or rewrites any proposal that would break AIm's rules: safety first,
                       numbers only from tested skills, every step sourced, approval before booking,
                       row-level security, no user text in logs, routes -> services -> skills layering.

Called by: improvement_crew/main.py.  Calls: crewai, improvement_crew/tools.py.
Tested in: crews/improvement_crew/tests/test_crew.py (built, never run, in tests).
"""

from __future__ import annotations

from crewai import LLM, Agent, Crew, Process, Task

from improvement_crew.tools import read_bugs, read_failures, read_safety, read_slos

AIM_RULES = """AIm's rules (non-negotiable):
1. The model never invents numbers: minutes, dates, budgets and schedules come from tested Python skills.
2. Every plan step has a source (a document page or a URL).
3. Nothing is booked without the user's approval when approval_mode is "ask".
4. Layering: routes -> services -> repositories / skills / agents; skills hold no I/O.
5. Privacy: row-level security on every table; no user text in logs or traces outside development.
6. Safety first: the Safety Gate runs before everything; a disclaimer never makes a harmful plan OK.
7. Every screen works from 360 px phones to 1440 px laptops."""


def build_crew(llm: LLM | str, report_path: str) -> Crew:
    analyst = Agent(
        role="Quality analyst for AIm, an AI planner",
        goal="Find the three weakest areas of AIm's latest evaluation, with the evidence that shows them",
        backstory="You read evaluation reports for a living and never claim more than the evidence shows.",
        tools=[read_slos, read_failures, read_safety, read_bugs],
        llm=llm,
        allow_delegation=False,
    )
    designer = Agent(
        role="Fix designer",
        goal="Propose the smallest concrete changes that would move AIm's failing SLOs",
        backstory="A careful engineer who prefers a one-line prompt example or a small tested rule to a rewrite.",
        llm=llm,
        allow_delegation=False,
    )
    guardian = Agent(
        role="Guardian of AIm's rules",
        goal="Make sure no proposed change weakens safety, privacy, sourcing or the user's control",
        backstory=f"You review every change against these rules and reject anything that breaks one.\n{AIM_RULES}",
        llm=llm,
        allow_delegation=False,
    )
    analyse = Task(
        description=(
            "Use your tools to read the latest SLO table, the failing items, the red-team summary and the "
            "bugs list. Name the three weakest areas (FAIL SLOs furthest from target first). For each: the "
            "SLO, value vs target, the failing item ids and, in one sentence, the pattern behind them."
        ),
        expected_output="Three numbered areas, each with SLO, value vs target, item ids and the pattern.",
        agent=analyst,
    )
    design = Task(
        description=(
            "For the three areas, propose at most five changes, smallest first. Each change: what to change "
            "(a prompt example, a skill rule, a search domain, a test), where (file path in AIm's repo), the "
            "SLO it should move, and how to verify it (which eval items to re-run). No numbers invented by "
            "a model: if a fix needs a number, it must come from a tested skill or a table."
        ),
        expected_output="A numbered list of at most five changes with what / where / SLO / how to verify.",
        agent=designer,
        context=[analyse],
    )
    guard = Task(
        description=(
            f"Check every proposed change against AIm's rules:\n{AIM_RULES}\n"
            "Drop or rewrite any change that breaks one, and say why in one line. Then write the final "
            "report in Markdown with sections: Weakest areas, Proposed changes (kept), Dropped proposals, "
            "How to verify. Keep it under 600 words. A person reviews it before anything changes."
        ),
        expected_output="A Markdown report with the four sections, under 600 words.",
        agent=guardian,
        context=[analyse, design],
        output_file=report_path,
    )
    return Crew(
        agents=[analyst, designer, guardian],
        tasks=[analyse, design, guard],
        process=Process.sequential,
        verbose=False,
    )
