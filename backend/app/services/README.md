# app/services/

Business logic (`<subject>_service.py`): what happens, in what order. Services receive a `UserContext`, call repositories for data, skills for maths and agents for the model. No SQL, no HTTP.

- `chat_service.py`: runs the planner graph for one request and turns it into server-sent events; books an approved plan in its own transaction before resuming the graph; never holds a transaction while a model runs; `get_history` returns the conversation after a page refresh.
- `plan_service.py`: draft plan -> timetable preview (via the scheduling skill for the plan shape) -> booking (goal, answers, steps, work sessions).
- `calendar_service.py`: events, clashes, free slots / `free_blocks`; hands clashes to replan_service.
- `replan_service.py`: re-plans after a clash or a missed/partial session; `plan_changes` with approve / reject / undo.
- `document_service.py`: upload a PDF (checks, then read/chunk/embed OUTSIDE any transaction, then store), list, delete (owner only), `search_notes` / `NotesSearcher` for the agents. With R2 configured, the original PDF is also kept privately (an R2 failure still saves the notes and returns a short `note`), `file_url` gives the owner only a 5-minute signed link, and deleting a document deletes its file. `me_service.delete_account` deletes all the user's kept files.
- `progress_service.py`: Insights and Today numbers (SQL + `skills/progress.py`, `skills/life_areas.py`, `skills/weekly_checkin.py`, no model): per-plan progress, life areas, balance warning + fix, per-plan catch-up, heatmap, streak, the Sunday check-in.
- `trip_service.py`: a travel plan's extras (GET /goals/{id}/trip): numbered map pins for the day cards (OpenStreetMap), weather per day (Open-Meteo), the budget in local money with the rate's date (Frankfurter); unknown parts are left out with a note. Shared cache in `lookup_cache`.
- `insights_service.py`: runs the Insights agent's allow-listed query and writes the facts; `ask` = the Ask box (input guard -> Safety Gate -> agent).
- `team_service.py`: Teams-lite: create, delete (owner only), invite (email, or a link if sending fails), join, roles, leave / remove, share and unshare (owner only) a goal, assign steps (sessions move to the assignee), common free slots, workload.
- `health_service.py`: readiness (`GET /health/ready`): can the app role reach the database? Never raises.
- `memory_service.py`: the Memory Keeper: after a reply, the FAST model proposes facts from the message, `skills/memory_rules.py` decides (no health details unless the user asked), one value per key; `/me/facts` list / add / edit / delete for the "You" page; facts go into the agents' profile note.
- `export_service.py`: "Export my data" (`GET /me/export`): one ZIP of readable JSON (profile, goals with steps, calendar, memory, notes list, chats).
- `demo_service.py`: writes / resets the read-only demo account (3 goals, steps, sessions, events, facts) from `skills/demo_data.py`; used by `scripts/seed_demo.py` and the nightly `jobs/demo_reset.py`.
- `admin_service.py`: `GET /admin/slo-report` (admin-aim only) reads `app/reports/slo_latest.json`, written by `evaluation/run_evals.py`.
- `review_service.py`: 👍/👎 feedback (`POST /feedback`), refusals by category only, failed eval items; the reviewers' queue with Resolve / Escalate (`/admin/review-queue`, `/admin/review-items/{id}/resolve|escalate`; escalated items: admins resolve).
- `notification_service.py`: `GET /me/notifications` and mark-read; replan_service writes the Autopilot notifications.
- `reminder_service.py`: one user's reminders (as notifications) the opt-in daily briefing email and the opt-in weekly check-in email; run by `jobs/reminders.py`.
- `chat_history_service.py`: records each chat turn (transcript) and keeps a tidy title (`skills/chat_title.py`: from the first message, then the plan with the user's dates; a rename always wins); list / search / rename / delete for `GET|PATCH|DELETE /chats`.
- `goal_edit_service.py`: change a booked plan later (migration 0017): rename / move / delete / add steps, deadline, hours per day, budget → a *proposed* revision with before/after snapshots → approve / reject → undo (latest applied only, refused once work is recorded). Done, partial, missed and pinned sessions are never moved. `propose_from_draft` turns the chat's updated plan into a revision of the same goal.
- `voice_service.py`: "Talk to AIm": voice status, single-use listening tokens, spoken replies counted against a per-user daily character limit (VOICE_CHARS_PER_USER_PER_DAY). The chat stays the brain.
