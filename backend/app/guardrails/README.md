# app/guardrails/

Checks that sit between people (or the model) and the system. Pure Python except `sql_guard.run`, which executes an already allow-listed query.

- `input_guard.py`: cleans every chat message (Unicode NFKC, invisible/control characters, length) and refuses data-fishing insights questions (SQL, other people's data, "ignore your instructions") before any model call or query.
- `sql_guard.py`: the Insights agent's only path to the database. Queries are registered at import (one SELECT/WITH, no `;`, no comments, no write/admin words, no system catalogs, parameters match the spec), then run with typed, bound parameters, `SET LOCAL statement_timeout` and a row limit, as `pilot_app` under row-level security. The model picks a query NAME and a period LABEL; it never writes SQL.
- The allow-list itself lives in `repositories/insights_repository.py` (all SQL stays in repositories).
