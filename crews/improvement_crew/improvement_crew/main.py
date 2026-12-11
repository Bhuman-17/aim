"""main.py — Run the Improvement Crew once: `uv run python -m improvement_crew.main [--model gpt-5-mini]`.
Writes crews/reports/improvement-<date>.md. Reads OPENAI_API_KEY from the project's one .env (never
prints it). One run costs a few cents (about 6-10 model calls).

Called by: a person, after an evaluation run.  Calls: improvement_crew/crew.py.
Tested in: crews/improvement_crew/tests/test_crew.py (argument handling, no model call).
"""

from __future__ import annotations

import argparse
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from improvement_crew.evidence import ROOT, latest_report


def report_path(day: date, out_dir: Path = ROOT / "crews" / "reports") -> Path:
    return out_dir / f"improvement-{day.isoformat()}.md"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AIm Improvement Crew")
    parser.add_argument("--model", default=os.environ.get("CREW_MODEL", "gpt-5-mini"))
    args = parser.parse_args(argv)

    load_dotenv(ROOT / ".env", override=False)  # read-only: the project's single .env
    if not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is not set (project .env).")
        return 1
    source = latest_report()
    if source is None:
        print("No evaluation report found in evaluation/reports. Run evaluation/run_evals.py first.")
        return 1

    from crewai import LLM

    from improvement_crew.crew import build_crew

    out = report_path(date.today())
    out.parent.mkdir(parents=True, exist_ok=True)
    build_crew(LLM(model=args.model), str(out)).kickoff()
    print(f"Report written: {out.relative_to(ROOT)} (from {source.name})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
