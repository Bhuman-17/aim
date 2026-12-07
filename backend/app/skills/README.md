# app/skills/

Governed skills: pure, tested calculators. No database, no network, no model. Every number AIm shows comes from here. `registry.py` lists which agent may call which skill. Each file has a matching test in `tests/unit/skills/`.

Scheduling by plan shape: `scheduler.py` (effort), `backward_scheduler.py` (countdown: latest-by dates from fixed lead-time shares), `routine_planner.py` (routine: progression table + placement). `replanner.py` re-books only what changed (clash, shorten, missed work), keeping order, deadline and done minutes; at most `MAX_CASCADE` later sessions shift, otherwise order is relaxed for that one session and flagged. `recurrence.py` expands repeating events (skipping deleted / moved occurrences) and works out a moved series. `plan_inputs.py` holds the fixed questions each shape needs (dates, level, sessions per week, weeks) and parses the answers.
- `progress.py`: Progress screen numbers: done minutes per session, summary + pace, burndown vs ideal, planned vs done per week, step progress.
- `periods.py`: period labels ("last_week") -> exact [start, end) in the user's time zone (the Insights agent picks labels, never dates).
