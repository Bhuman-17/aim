# app/repositories/

All SQL lives here (`<subject>_repository.py`). Functions take a database session and return models. Row-level security already filters by user; filters here are for meaning, not security.

- `document_repository.py`: documents and chunks; `keyword_search` (tsvector) and `vector_search` (pgvector cosine) each return ranked chunk ids for `rag/retriever.py`.
- `progress_repository.py`: steps and sessions of several goals in two queries.
- `insights_repository.py`: the allow-list of read-only progress queries, each run through `guardrails/sql_guard.py`.
- `team_repository.py`: teams, members, invitations, shared goals and steps, `team_busy` (busy times only, through `app_team_busy`) and `workload`.
- `health_repository.py`: `ping` (SELECT 1) for the readiness probe; reads no table.
