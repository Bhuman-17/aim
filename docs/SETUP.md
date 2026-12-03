# Setup — local first, hosting later

## What Claude Code does vs what you do

| Step | Who | Why |
| --- | --- | --- |
| Create the ONE master `.env` at the project root from `.env.example` and paste keys | **You** (done) | Keys never pass through an AI chat or log |
| Start the local database (Docker), run migrations, run tests | Claude Code | |
| `git init`, first commit, create a **private** GitHub repo with `gh` | Claude Code | Needs `gh auth login` done once by you |
| Create the Neon project, Auth0 API + app, Langfuse project | **You** (later, before hosting) | `AGENTS.md`: agents never change dashboards |
| Run migrations on Neon | **You** (later) | `AGENTS.md`: agents never run SQL on Neon |

## The master `.env`

One file at the project root, copied from `.env.example`. The backend reads every name without
`VITE_`; Vite reads only `VITE_*` names. On Render/Vercel there is no file: paste the values into
each dashboard (backend names into Render, `VITE_*` into Vercel).

## Before you sleep (5 minutes)

1. Docker Desktop is running.
2. `gh auth login` done once (so Claude Code can create the private repo and push).
3. The master `.env` exists at the project root with at least `OPENAI_API_KEY` filled.
4. In Claude Code, allow the tools it needs for the night (file edits and commands such as
   `uv`, `npm`, `docker`, `git`, `gh`) so it doesn't sit waiting at a permission prompt.
   Don't give it blanket permission to do anything.
5. Start it with: *"Overnight run: read CLAUDE.md, AGENTS.md and docs/QA_STATUS.md, then follow the
   Overnight run section."*

## Later: hosting (after the app works locally)

1. **Neon:** new project "pilot" → owner connection string → `DB_MIGRATION_URL`; SQL editor:
   `CREATE ROLE pilot_app LOGIN PASSWORD '<new password>';` → run `uv run alembic upgrade head`
   from your machine → `pilot_app` connection string → `DB_URL`.
2. **Auth0:** create API "Pilot API" (identifier → `API_AUDIENCE`) and SPA app "Pilot Web"
   (callback/logout/web origin: your Vercel URL and `http://localhost:5173`); set `AUTH_MODE=auth0`
   and the `VITE_AUTH0_*` values. Create two test users.
3. **Render** (backend Docker, 1 CPU / 2 GB) and **Vercel** (frontend): copy env values into their dashboards.
