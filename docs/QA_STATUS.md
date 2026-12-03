# QA status — progress log

Newest entry first. Every session ends by adding an entry and a **Next action** line.

---

## Day 1 — Foundations (built in Claude's workspace, 3 Dec 2026)

### What exists
- **Repo structure** as in the blueprint (sections 16–18): `CLAUDE.md`, `AGENTS.md`, docs (architecture,
  code tour, glossary, 4 ADRs), folder READMEs, header docstring in every backend file.
- **Skills** (`backend/app/skills/`): `time_block`, `priority_score`, `effort_estimator`, `slot_finder`,
  `scheduler`, `conflict_checker`, `recurrence`, `registry`.
- **Database:** models for 10 tables; migration `0001` with tables, 3 helper functions, the `pilot_app`
  role grants and row-level security policies.
- **API** (`/api/v1`): `GET /health`, `GET /me`, `PUT /me/preferences`, `POST|GET /goals`,
  `GET /goals/{id}`, `POST /goals/{id}/archive`, `POST /events` (returns clashes),
  `PATCH|DELETE /events/{id}`, `GET /calendar`, `GET /calendar/free-slots`.
- **Frontend:** layout (side nav / bottom tabs), Calendar (week list, free time, quick "Busy now"
  buttons, add event, clash notice), Goals (list + create), Settings (preferences), Chat and
  Progress placeholders, ErrorBoundary on every page, Auth0 gate with `VITE_AUTH_MODE=local` for dev.

### Verified in Claude's workspace
| Check | Result |
| --- | --- |
| Backend unit tests (`pytest`) | **21 passed** — incl. 300 random calendars: no overlaps, sessions always inside free time |
| Python compile (all files) | OK |
| Migration 0001 on real Postgres 16 | Applied cleanly |
| Row-level security (manual SQL run as `pilot_app`) | User B saw 0 of user A's goals/events; insert into A's space refused; unfiltered UPDATE changed 0 rows |
| Frontend syntax (TypeScript transpile of every file) | OK |

### NOT yet verified (no package installs were possible in that workspace)
- [ ] `uv sync` and the API actually running (routes, deps, services, repositories were compile-checked only).
- [ ] `tests/integration/test_row_level_security.py` (needs `TEST_DB_OWNER_URL`; it is skipped otherwise).
- [ ] `npm install`, `npm run build`, `npm run test` (ErrorBoundary test), `npm run lint`.
- [ ] ruff / mypy (configured in `pyproject.toml`, never run yet).
- [ ] `uv.lock` and `package-lock.json` do not exist yet; they are created by the first install.

### Differences from the blueprint doc (intentional)
- `models/work_session.py` / table `work_sessions` (blueprint said `session.py`/`sessions`), to avoid confusion with DB sessions.
- `goal_answers` table (blueprint said `goal_profile`).
- RLS uses a separate non-owner app role instead of FORCE ROW LEVEL SECURITY (see `docs/adr/0002`).
- Env var names follow FinDoc's where possible (`AUTH_MODE`, `AUTH0_DOMAIN`, `API_AUDIENCE`, `OPENAI_API_KEY`).
- Old Project Pilot code is not carried over; its useful logic was rewritten as tested skills.

### Design update (3 Dec, evening) — read before Day 2
`CLAUDE.md` now includes: plan ANY goal via four plan shapes (effort, countdown, routine, itinerary),
the Safety Gate (allow / allow_with_care / clarify / support / refuse), disclaimers, Day 0 local
setup and the Overnight run rules. New files: `docs/SETUP.md`, `docs/DISCLAIMERS.md`,
`docs/SAFETY_EXAMPLES.md`, `evaluation/datasets/safety_redteam.yaml` (104 cases).

### Env update (3 Dec, 22:15)
One master `.env` at the project root for backend and frontend (user-created and filled). `config.py`
reads it (all FinDoc-style names supported; ALGORITHMS / ADMIN_ROLES accept JSON or comma lists, tested),
Vite reads it via `envDir: ".."`, `.env.example` lists every name with no secrets, `frontend/.env.example` removed.

### Waiting for you
- (none yet)

### Next action
**Day 0 first** (`CLAUDE.md` → "Day 0 — Local setup"), then **Day 1 finish on your machine (Claude Code):** run `docker compose up -d db`, `cd backend && uv sync &&
uv run alembic upgrade head && uv run pytest`, start the API and click through `/docs`
(`GET /me`, `POST /goals`, `POST /events`, `GET /calendar/free-slots`). Then `cd frontend && npm install
&& npm run build && npm run test`. Run `uv run ruff check --fix app tests` and fix anything mypy reports.
Set `TEST_DB_OWNER_URL=postgresql://pilot_owner:pilot_owner@localhost:5432/pilot` and run the RLS test.
Fix whatever fails, commit "chore: day 1 verified locally", then start **Day 2** from `CLAUDE.md`.
