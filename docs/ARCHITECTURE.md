# Architecture

Pilot is a React app talking to a FastAPI backend, which talks to Postgres (with row-level security)
and, from Day 2, to OpenAI through a LangGraph agent graph.

## Layers (calls only go down)

```text
frontend (React)             pages -> components -> hooks -> api/*.ts
        | HTTPS + Bearer token (or AUTH_MODE=local in development)
backend
  api/routes/*_routes.py     HTTP only: parse input, call one service, return output
  api/deps.py                who is asking + their database session (UserContext)
  services/*_service.py      business rules: what happens, in what order
  agents/ (Day 2+)           LangGraph: router, clarifier, curriculum, critic, replanner...
  skills/                    pure, tested calculators: no database, no model, no network
  repositories/              all SQL
  models/                    table definitions
  db/session.py              connections; sets app.user_id for row-level security
Postgres (Neon)              tables + RLS policies + 3 helper functions (migration 0001)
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

## Data model (Day 1)

```text
users 1-* memberships *-1 spaces 1-* goals 1-* steps 1-* work_sessions
                               spaces 1-* events
users 1-1 preferences          goals 1-* goal_answers        goals 1-* plan_changes
```

## Time

Every datetime crossing the API carries a time zone. Services convert to the user's time zone
(`UserContext.tz`) before calling skills, so "weekday" and "working hours" mean the user's local day.
