# Code tour — follow real requests through the files

Update this file whenever a feature adds a step to a path.

## 1. "I'm meeting a friend Saturday 5 to 8 pm" (works today, Day 1)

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
6. The reply is `EventCreatedOut`: the event + its clashes. The transaction commits.
7. **Day 3 adds:** `skills/replanner.py` moves the clashing sessions → a `plan_changes` row →
   preview → approve or undo.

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
