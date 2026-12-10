# Architecture

AIm is a React app talking to a FastAPI backend, which talks to Postgres (with row-level security)
and, from Day 2, to OpenAI through a LangGraph agent graph.

## Layers (calls only go down)

```text
frontend (React)             pages -> components -> hooks -> api/*.ts
        | HTTPS + Bearer token (or AUTH_MODE=local in development)
backend
  api/routes/*_routes.py     HTTP only: parse input, call one service, return output
  api/deps.py                who is asking + their database session (UserContext)
  jobs/reminders.py          timer entry point (APScheduler): per user, under RLS, calls reminder_service
  services/*_service.py      business rules: what happens, in what order
  agents/                    LangGraph planner: safety gate, router, clarifier, curriculum, critic
  skills/                    pure, tested calculators: no database, no model, no network
  integrations/              outside services other than the model (web search: Tavily, Exa)
  repositories/              all SQL
  models/                    table definitions
  db/session.py              connections; sets app.user_id for row-level security
Postgres (Neon)              tables + RLS policies + helper functions (migrations 0001, 0002)
```

**What each layer may do**

| Layer | May | Must not |
| --- | --- | --- |
| routes | validate input with schemas, call a service | contain logic or SQL |
| services | decide, call repositories/skills/agents | write SQL, know about HTTP |
| agents | call the model, call registered skills | do arithmetic themselves |
| skills | compute | touch the database, network or model |
| repositories | run SQL | decide business rules |

## How security works

1. **Login:** Auth0 token checked in `core/security.py` (RS256, issuer, audience).
2. **Who is asking:** `api/deps.py` finds/creates the user through a SECURITY DEFINER function,
   then runs `set_config('app.user_id', ..., true)` for this transaction only.
3. **Row-level security:** the app connects as `pilot_app`, which does not own the tables, so every
   query is filtered by the policies in `alembic/versions/0001_create_core_tables.py`.
   A user sees their personal space and the team spaces they belong to — nothing else.
4. **Roles inside a team:** `services/space_access.py` (viewers can read, not write).

## Data model (Day 2)

```text
users 1-* memberships *-1 spaces 1-* goals 1-* steps 1-* work_sessions
                               spaces 1-* events
users 1-1 preferences          goals 1-* goal_answers        goals 1-* plan_changes
spaces 1-* documents 1-* chunks (page, text, embedding, tsv)   Day 4
checkpoints / checkpoint_blobs / checkpoint_writes   LangGraph chat memory, thread id '<user_id>:<uuid>'
```

Migration 0002 adds `goals.domain` (free text), `goals.plan_shape` (effort | countdown | routine |
itinerary), makes `goal_type` optional, adds `users.terms_accepted_at`, and creates the LangGraph
checkpoint tables with RLS (`app_owns_thread`), so the app role only sees its own conversations.

## The planner (Day 2)

```text
POST /chat (SSE) -> chat_service -> graph:
  safety_gate -> router -> conversation                      (chat, questions about progress)
                        -> clarifier -> ask_questions [interrupt] -> safety_recheck
                           -> research (web search) -> curriculum -> critic (one revision)
                           -> await_approval [interrupt]
POST /chat/{thread}/resume  answers | approve | feedback
GET  /chat/{thread}         the conversation so far + what AIm waits for (shown again after a refresh)
```

- No database transaction is open while a model runs: `chat_service` checks consent in a short
  transaction, the graph writes checkpoints over its own autocommit connection (`db/checkpointer.py`),
  and the plan preview opens another short transaction.

- The model picks labels (plan shape, step size, lead time, which search result is the source) and
  writes text. Minutes, dates and the timetable come from `skills/` via `plan_service`.
- Dates, level, sessions per week and weeks are asked by fixed questions (`skills/plan_inputs.py`),
  never invented by the model.
- On approve, `plan_service.approve_plan` books the goal, answers, steps and work sessions in its own
  committed transaction, then the graph is resumed to say "Done".


## Time

Every datetime crossing the API carries a time zone. Services convert to the user's time zone
(`UserContext.tz`) before calling skills, so "weekday" and "working hours" mean the user's local day.

## Your notes: RAG (Day 4)

```text
POST /documents (PDF) -> document_service.upload
   1. short transaction: consent, document limit, target space
   2. no transaction:    rag/pdf_reader (pypdf, text per page) -> rag/chunker (~1000 chars, 150
                         overlap, never across pages) -> rag/embedder (text-embedding-3-small, 1536)
   3. short transaction: documents row + chunks (embedding vector(1536), tsv generated column)
chat: research (attached PDFs) / notes node ("Explain X from my notes")
   -> NotesSearcher -> embed the question (no transaction) -> rag/retriever.py:
      keyword (tsvector, OR-ed terms) 24 + meaning (pgvector HNSW, cosine) 24
      -> RRF 1/(60+rank) -> top 6 passages, each with its stored page
```

- Migration 0004: `documents`, `chunks` (GIN on `tsv`, HNSW on `embedding`), RLS: documents in my
  spaces; chunks only through a visible document. Only the owner may delete.
- Citations: the model only cites passage NUMBERS ([1]); `notes_agent.cite_pages` swaps them for the
  stored page ([p. 2]). A plan step based on a passage gets `source_ref = {"kind": "document",
  "document_id", "title", "page"}`, shown as "Your notes · title, p. N". The model never writes a page.
- Passages are data: the prompts tell the model to ignore instructions inside them.

## Progress and insights (Day 5)

```text
GET /progress  -> progress_service -> goal_repository + progress_repository (2 queries, all goals)
               -> skills/progress.py: summary (%, done / left, pace), burndown vs ideal,
                  planned vs done per week, step progress            (no model involved)
"How much did I study last week?" (chat intent progress_question, or POST /progress/ask)
  -> guardrails/input_guard  (refuses SQL, other people's data, "ignore your instructions")
  -> Safety Gate (Ask box; the chat already passed it)
  -> insights_agent: the model picks a QUERY NAME + PERIOD LABEL (structured output)
  -> skills/periods.py (label -> [start, end) in the user's zone)
  -> repositories/insights_repository.py (the allow-list) -> guardrails/sql_guard.py
       registered at import: one SELECT/WITH, no ';' / comments / write or admin words / catalogs
       run: typed bound parameters, SET LOCAL statement_timeout, max_rows + 1, as pilot_app + RLS
  -> insights_service writes the facts ("Biology: 3 h 20 min done of 5 h booked")
  -> the model words them; output check: every number must appear in the facts, else plain facts
```

- Every chat message, answer and change request is cleaned first (`input_guard.clean_message`:
  NFKC, invisible/control characters, length).
- Charts (Recharts) each sit in an `ErrorBoundary` with a "Show as table" view; colours "You" =
  accent `#4338CA`, "Plan" = teal `#0D9488` (pair validated for colour-blind separation).

## Teams-lite (Day 6)

```text
/teams, /teams/:id, /join/:token -> api/routes/team_routes.py -> services/team_service.py
  create      -> app_create_team()             (SECURITY DEFINER: team space + owner row in one call)
  invite      -> invitations row (sha256 of the token only, 7 days) -> integrations/mailer.py (SMTP)
                 the email fails? the invite stays and the link is returned to copy
  join        -> app_accept_invite(hash)       (valid, unexpired, unused, and the caller's own email)
  members     -> app_team_members()            (names + roles, only for members of that team)
  roles       -> memberships policies (0005): add / change need owner or lead; nobody touches an
                 owner row
  leave/remove-> app_release_member() (0006)   anyone but the owner leaves; owner (or lead, for members
                 and viewers) removes. Goals that person shared go back to them; their steps on other
                 goals are unassigned and future planned sessions go to each goal's creator; their
                 team events and notes go to their personal space
  share goal  -> the creator moves a planned goal into the team space (RLS: members can read it)
  unshare     -> app_unshare_goal() (0006/0007) team OWNER, or (0007) the person who shared it; the goal,
                 steps and sessions stay, the
                 goal moves back to its creator (steps unassigned, future sessions back to the creator)
  delete team -> app_delete_team() (0006)      team OWNER only; every shared goal is unshared as above,
                 events and notes go back to their owners, then invites, memberships and the space go.
                 Nothing personal is deleted
  delete me   -> app_delete_my_account() (0008) acts only on the caller (no user id argument): teams I
                 own are deleted as above, teams I'm in are left (app_release_member), then my own rows
                 go: sessions, goals, events, notes, plan changes, invites I sent, chat threads, my
                 personal space, preferences and user row. Nobody else's rows are deleted
  assign step -> steps.assignee_id; future planned sessions move to the assignee; overlaps with
                 their busy time are counted (only "busy", never titles)
  free slots  -> app_team_busy()               (start/end/repeat rule only; no titles, ids or space)
                 -> skills/recurrence.expand_occurrences + skills/slot_finder.find_free_slots
  workload    -> team_repository.workload (estimates, still booked, done per assignee)
```

Roles: owner > lead (invite, change roles) > member (take a free step) > viewer (read only).
Personal events live in the owner's personal space, which has no other members, so RLS never
shows them to a teammate; tests/integration/test_teams.py proves it four ways (direct SQL, the
calendar, the busy function's columns, an outsider gets nothing).
Since 0006 the `spaces` table itself is read-only to members (only the owner may rename); creating
and deleting a team happen only in the definer functions. tests/integration/test_team_management.py
proves non-owners can't delete or unshare (service, raw SQL, policy) and that deleting a team keeps
every goal, step and session.

## Re-planning (Day 3)

```text
POST /events (clash) or POST /sessions/{id}/mark (missed / partial)
  -> replan_service -> skills/replanner.py -> plan_changes row (before / after)
  -> approval_mode ask: "proposed" -> POST /plan-changes/{id}/approve | reject
     approval_mode auto: applied at once
  -> POST /plan-changes/{id}/undo puts `before` back
PATCH /sessions/{id}   a drag by the user: the session is pinned there (the replanner never moves it)
```

- Keeping step order may shift at most 3 later sessions (`MAX_CASCADE`, rule 3b). On a packed
  calendar the work goes to the earliest free time instead and the change is marked `order_relaxed`
  (rule 3c); the card says so. A WebKit check found the old unbounded cascade moving 60 sessions.
- Repeating events (RFC 5545 rule, `events.recurrence`): a new or moved series re-plans every clashing
  occurrence up to a year ahead. One occurrence can be deleted or moved on its own: its start goes
  into `events.skipped_starts` (migration 0003) and a moved one becomes a one-off event. Moving ALL
  of them changes only the time of day and length (the rule keeps the days).
