# crews/

CrewAI crews that work **on** AIm, not inside it. The app's agents (Safety Gate, Router, Clarifier,
Curriculum, Critic...) are a LangGraph graph in `backend/app/agents/`; a crew here is a separate
program with its own Python environment, run by a person.

## Improvement Crew (`improvement_crew/`)

Turns the latest evaluation into a short, safe list of fixes for a person to review. It **reads**
evidence and **writes** one Markdown report; it never edits code, prompts or data.

| Agent | Does | Tools |
| --- | --- | --- |
| Quality analyst | names the 3 weakest areas with the failing item ids | SLO table, failing items, red-team summary, `docs/BUGS.md` (read-only) |
| Fix designer | at most 5 small, concrete changes: what, where (file), which SLO, how to verify | none |
| Guardian | drops or rewrites any change that breaks AIm's rules (safety, sourcing, numbers from skills, approval, RLS, privacy, layering) and writes the report | none |

```bash
cd crews/improvement_crew
uv sync                                    # its own .venv (link-mode copy: the folder is in OneDrive)
uv run pytest                              # no model calls
uv run python -m improvement_crew.main     # one run, a few cents: crews/reports/improvement-<date>.md
uv run python -m improvement_crew.main --model gpt-5-nano
```

It reads `OPENAI_API_KEY` from the project's single `.env` (never printed) and the newest full
report in `evaluation/reports/`. CrewAI telemetry is switched off.

`reports/`: the crew's reports, kept in git so changes can be traced back to the evidence.
