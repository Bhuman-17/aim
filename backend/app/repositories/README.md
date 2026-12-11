# app/repositories/

All SQL lives here (`<subject>_repository.py`). Functions take a database session and return models. Row-level security already filters by user; filters here are for meaning, not security.

- `document_repository.py`: documents and chunks; `keyword_search` (tsvector) and `vector_search` (pgvector cosine) each return ranked chunk ids for `rag/retriever.py`.
- `progress_repository.py`: steps and sessions of several goals in two queries.
- `insights_repository.py`: the allow-list of read-only progress queries, each run through `guardrails/sql_guard.py`.
- `team_repository.py`: teams, members, invitations, shared goals and steps, `team_busy` (busy times only, through `app_team_busy`), `workload`, and (0006) `unshare_goal`, `release_member`, `delete_team` through SECURITY DEFINER functions that never delete a goal or session.
- `health_repository.py`: `ping` (SELECT 1) for the readiness probe; reads no table.
- `fact_repository.py`: `user_facts` list / upsert (one value per key) / delete / trim the oldest chat-learned facts.
- `export_repository.py`: "Export my data": every row the user OWNS (goals, steps, answers, sessions, events, facts, notes list without storage keys, chats) as plain dicts.
- `demo_repository.py`: clears the demo login's own goals, events, facts and chats before `services/demo_service.py` writes the demo again.
- `notification_repository.py`: add, latest, unread count, mark read (one or all).
- `reminder_repository.py`: user ids for the reminder job (SECURITY DEFINER, ids only), a user's planned sessions in a window, insert-if-new on the unique dedupe key (migration 0014).
- `eval_report_repository.py`: `eval_reports` (migration 0019): the newest evaluation SLO report (admins and reviewers read under RLS); `add()` is for the owner role only (run_evals.py, scripts/publish_slo_report.py).
- `review_repository.py`: `feedback` and `review_items` (migration 0015); a user's 👎 and refusal categories enter the queue through `app_queue_review()` (SECURITY DEFINER); reviewers read and update under RLS via `app.roles`.
- `chat_repository.py`: past chats (migration 0016): get / create / list with search over titles and messages, add transcript items, items in order, delete.
- `goal_revision_repository.py`: goal revisions (migration 0017): add / get / list / latest applied, plus the goal's sessions and the deletes an edit needs.
- `photo_cache_repository.py`: the shared Unsplash cache (migration 0018): get, upsert.
- `lookup_cache_repository.py`: the shared trip-extras cache (migration 0022): get a fresh row, upsert.
