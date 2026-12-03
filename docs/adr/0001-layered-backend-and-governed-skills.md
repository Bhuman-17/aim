# 0001 — Layered backend, and all numbers from governed skills

**Status:** accepted (Day 1)

## Decision
The backend is split into routes → services → repositories / skills / agents, and every number
the app relies on (minutes, dates, scores, schedules) comes from a pure, tested function in
`app/skills/`. The model only chooses labels and writes explanations.

## Options considered
1. Let the model estimate time and build the schedule (the old Project Pilot code did this for
   time and priority). Simple, but results change between runs and can't be tested.
2. Let the model call skills, and keep skills pure. **Chosen.**

## Why
- FinDoc reached accuracy 1.0 by moving every figure into skills.
- Pure functions can be tested with hundreds of random cases (see `test_scheduler.py`).
- Each layer has one job, so a newcomer can find any behaviour by its layer.
