# Pilot — an agentic planner for everything

Type a goal ("Build an agentic RAG project in 6 weeks", "Delhi trip 6–9 Dec", "Our team ships the
app by 15 Jan"). Pilot asks a few smart questions, builds a plan with a source for every step, fits it
into your real calendar, and re-plans when life changes (quick events, missed sessions, team meetings).

**Core rule:** the model asks and explains; it never invents numbers. Hours, dates and schedules
come from tested Python skills (`backend/app/skills/`).

## Status
Day 1 of a 7-day MVP. See `docs/QA_STATUS.md` for what works today and the next action,
and `CLAUDE.md` for the full plan.

## Run it locally (Windows, macOS or Linux)

You need: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 20+, Docker Desktop, Git (Git Bash on Windows).

```bash
# 1. Database (local Postgres + pgvector)
docker compose up -d db

# 2. Backend
cd backend
# the ONE master .env lives at the project root: cp .env.example .env (then fill in)
uv sync
uv run alembic upgrade head      # creates tables + row-level security
uv run pytest                    # 21 tests, no paid calls
uv run uvicorn app.main:app --reload   # open http://localhost:8000/docs

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                      # open http://localhost:5173
```

Local defaults already in `.env.example` (project root):
```
DB_URL=postgresql+psycopg://pilot_app:pilot_app@localhost:5432/pilot
DB_MIGRATION_URL=postgresql+psycopg://pilot_owner:pilot_owner@localhost:5432/pilot
AUTH_MODE=local
```

## One-time dashboard setup (about 15 minutes, before deploying)

1. **Neon** → New project "pilot" → copy the owner connection string into `DB_MIGRATION_URL`.
   In the SQL editor run `CREATE ROLE pilot_app LOGIN PASSWORD '<new password>';`, then run the
   migration from your machine, then put the `pilot_app` connection string into `DB_URL`.
2. **Auth0** (same tenant as FinDoc is fine) → APIs → Create API "Pilot API", identifier e.g.
   `https://api.pilot.local` → `API_AUDIENCE`. Applications → Create "Pilot Web" (Single Page App),
   allowed callback/logout/web origin `http://localhost:5173` → put domain + client id in
   `VITE_AUTH0_*` in the root `.env`. Create two test users for browser tests.
3. **Langfuse** → New project "pilot" → keys into `LANGFUSE_*`.
4. **OpenAI** → platform.openai.com → API key into `OPENAI_API_KEY` (API billing is separate from ChatGPT).

## Project map
- `CLAUDE.md` — plan and rules for Claude Code (read first)
- `AGENTS.md` — what AI coding agents may and may not do
- `docs/ARCHITECTURE.md` — layers and how a request flows
- `docs/CODE_TOUR.md` — follow real requests through the files
- `docs/GLOSSARY.md` — goal, step, work session, event, space
- `docs/adr/` — why each big decision was made
- `backend/` — FastAPI, SQLAlchemy, Alembic, skills, (agents from Day 2)
- `frontend/` — React, Vite, TypeScript, TanStack Query
