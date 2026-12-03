# app/skills/

Governed skills: pure, tested calculators. No database, no network, no model. Every number AIm shows comes from here. `registry.py` lists which agent may call which skill. Each file has a matching test in `tests/unit/skills/`.

Scheduling by plan shape: `scheduler.py` (effort), `backward_scheduler.py` (countdown: latest-by dates from fixed lead-time shares), `routine_planner.py` (routine: progression table + placement). `plan_inputs.py` holds the fixed questions each shape needs (dates, level, sessions per week, weeks) and parses the answers.
