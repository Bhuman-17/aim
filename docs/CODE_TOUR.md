# Code tour — follow real requests through the files

Update this file whenever a feature adds a step to a path.

## 1. "I'm meeting a friend Saturday 5 to 8 pm" (Day 1 + Day 3 re-planning)

1. Frontend sends `POST /api/v1/events` with title, `starts_at`, `ends_at` (with time zone).
2. `backend/app/main.py` — the router for `/api/v1/events` was registered here.
3. `api/deps.py` — `get_user_context` checks the login (`core/security.py`), opens a transaction
   (`db/session.py`), finds the user, sets `app.user_id` for row-level security.
4. `api/routes/event_routes.py` — `add_event` receives an `EventCreate` (validated by
   `schemas/event_schemas.py`: end after start, time zone required).
5. `services/calendar_service.py` — `add_event`:
   - `services/space_access.py` picks the space (personal by default) and checks the role;
   - `repositories/event_repository.py` inserts the row (RLS's WITH CHECK confirms the space);
   - `_clashes_for` loads planned sessions in that time (`repositories/work_session_repository.py`)
     and calls `skills/conflict_checker.py` → which sessions clash and whether to move or shorten.
6. If anything clashes, `services/replan_service.py` → `replan_after_event`: loads the open sessions
   with step position and goal deadline, free time WITHOUT the clashing sessions
   (`calendar_service.free_blocks(exclude_session_ids=...)`), then `skills/replanner.py` → which
   sessions move / shorten / stay (and, only if order leaves no room, up to 3 later ones that
   cascade; past that, the work goes to the earliest free time, flagged `order_relaxed`).
   A repeating event checks every occurrence up to a year ahead (`calendar_service._blocks_to_check`).
   The result is a `plan_changes` row (`before` = the sessions as they were, `after` = the proposal):
   "proposed" when `approval_mode` is ask, applied at once when auto.
7. The reply is `EventCreatedOut`: the event, its clashes and the `plan_change`. The transaction commits.
8. The Calendar shows the re-plan card. "Move them" → `POST /plan-changes/{id}/approve` (checks the
   proposal isn't stale, 409 if it is) → sessions updated. "Undo" → `/undo` puts `before` back and
   deletes the sessions the change created.

## 1b. "I missed yesterday's session" (Day 3)

Tap the session → Missed (or Partly + minutes) → `POST /sessions/{id}/mark` →
`replan_service.mark_session`: saves the status and `actual_minutes`, then `skills/replanner.py` →
`rebook_missed` finds new time for the minutes still to do → a `plan_changes` proposal, as above.

## 2. "What free time do I have this week?" (works today, Day 1)

1. `GET /api/v1/calendar/free-slots?start=...&end=...` → `api/routes/calendar_routes.py`.
2. `services/calendar_service.py` → `free_slots`:
   - `busy_blocks`: events in range (`event_repository`) expanded by `skills/recurrence.py`
     (e.g. college every weekday) + planned work sessions;
   - `day_window_for_user`: working hours and weekdays from `preferences`;
   - `skills/slot_finder.py` → free blocks ≥ 30 min, never in the past.

## 3. "I want to build an agentic RAG project" (Day 2)

Router → Clarifier (questions, `interrupt()`) → Curriculum (steps; minutes from
`skills/effort_estimator.py`) → Critic → `services/plan_service.py` (free slots →
`skills/scheduler.py` → preview) → `interrupt()` for Approve → steps + work sessions saved.

## 4. "Explain enzymes from my notes" (Day 4)

1. Chat composer → **Notes** → Upload a PDF → `POST /api/v1/documents` → `api/routes/document_routes.py`
   → `services/document_service.py upload` → `rag/pdf_reader.py` → `rag/chunker.py` →
   `rag/embedder.py` → `repositories/document_repository.py add_document`.
2. The message goes to `POST /chat` with `document_ids` → graph → Router says `notes_question` →
   `agents/notes_agent.py answer` → `NotesSearcher.search` → `rag/retriever.py` (keyword + vector,
   RRF, top 6) → the model answers citing [1], [2] → `cite_pages` turns them into [p. N].
3. Planning a goal with notes attached: `curriculum_agent.research` adds the passages as sources
   first; a step that uses one cites "Your notes · title, p. N" on the plan card.

## 5. "How much did I study last week?" (Day 5)

1. Progress tab → `pages/DashboardPage.tsx` → `GET /api/v1/progress` → `api/routes/progress_routes.py`
   → `services/progress_service.py` → `repositories/progress_repository.py` → `skills/progress.py`.
2. The Ask box (or the chat) → `POST /api/v1/progress/ask` → `services/insights_service.py ask` →
   `guardrails/input_guard.py` → `agents/safety_gate_agent.py` → `agents/insights_agent.py` →
   `InsightsRunner.run` → `skills/periods.py` + `repositories/insights_repository.py` →
   `guardrails/sql_guard.py` → facts → the answer (numbers checked against the facts).

## 6. "Invite my teammate and split the launch" (Day 6)

1. Teams (side nav, or the Goals page on phones) → `pages/TeamsPage.tsx` → `POST /api/v1/teams` →
   `api/routes/team_routes.py` → `services/team_service.py create_team` → `repositories/team_repository.py`
   (`app_create_team`).
2. Invite → `components/team/MembersSection.tsx` → `POST /teams/{id}/invites` → `team_service.invite` →
   `integrations/mailer.py SmtpMailer`. The email links to `/join/<token>` → `pages/JoinTeamPage.tsx`
   → "Join team" → `POST /teams/invites/accept` (token in the body) → `app_accept_invite`.
3. Share a goal and pick who does each step → `components/team/SharedGoals.tsx` →
   `POST /teams/{id}/goals`, `PATCH /teams/{id}/steps/{step_id}` → `team_service.assign_step`.
4. "When is everyone free?" → `components/team/CommonSlots.tsx` → `GET /teams/{id}/free-slots` →
   `app_team_busy` (busy times only) → `skills/slot_finder.py`. Workload → `components/team/WorkloadChart.tsx`.
5. Tidy up (owner) → "Unshare" on a goal in `SharedGoals.tsx` → `DELETE /teams/{id}/goals/{goal_id}` →
   `team_service.unshare_goal` → `app_unshare_goal`; "Delete team…" in `components/team/DeleteTeamSection.tsx`
   → `DELETE /teams/{id}` → `team_service.delete_team` → `app_delete_team`. Leave (anyone else) →
   `MembersSection.tsx` → `DELETE /teams/{id}/members/{me}` → `app_release_member`. Migration 0006.
