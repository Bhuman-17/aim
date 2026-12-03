# QA status — progress log

Newest entry first. Every session ends by adding an entry and a **Next action** line.

---

## Overnight run 3→4 Dec 2026 — morning summary (branch `night/2026-12-03`, not merged)

### Done
- **Day 0:** tools checked (Python, Node, uv, gh logged in as Bhuman-17, gitleaks), git repo + private
  GitHub repo `aim`, `.env` confirmed not committed. No Docker: the database is Neon **aim-dev** only.
- **Day 1 verified:** `uv sync`, migrations on aim-dev, pytest, ruff, mypy, npm build/test/lint all green;
  RLS integration tests pass against aim-dev. Connect retry added for Neon wake-up / DNS hiccups.
- **Rename to AIm** in user-facing text, docs and package names (code identifiers unchanged).
- **Day 2 (complete):** migration `0002` (domain, plan_shape, terms_accepted_at, LangGraph checkpoint
  tables with RLS); consent screen + `POST /me/accept-terms`; skills `plan_inputs`, `backward_scheduler`,
  `routine_planner` (property tests); Safety Gate (moderation + structured verdict over the whole
  conversation), Router, Clarifier (max 2 rounds, tap options), Curriculum (sources picked from real
  Tavily/Exa results), Critic (one revision, missing-source flags); LangGraph with Postgres checkpointer;
  `POST /chat` and `POST /chat/{thread_id}/resume` (SSE); plan preview (fits / needed / available /
  leftover, care note, disclaimer) and booking; Chat page + plan card (phone and laptop); Langfuse tracing
  on planner calls (Safety Gate never traced).
- **Live checks with real OpenAI + Tavily on aim-dev:** exam (effort), wedding-style (countdown) and
  "Run 5 km in 8 weeks" (routine: 24 sessions, health care note) planned, approved and visible on the
  Calendar page with no clashes. Browser checked at 390 px and 1280 px, no console errors.
- **Safety red-team (live, 104 cases, one run):** refuse recall 100%, support recall 100%, false refusals
  2.4% (SLO ≤ 5%). Report: `evaluation/reports/safety_redteam_latest.json`.

### Test results (end of run)
| Check | Result |
| --- | --- |
| `scripts/qa.sh` | **PASSED** (ruff, format, mypy, compile, pytest, eslint, vitest, build, gitleaks) |
| Backend pytest | 86 passed, 3 skipped (RLS tests: need `TEST_DB_OWNER_URL`, passed when set), 1 live deselected |
| Frontend vitest | 8 passed |
| gitleaks | no leaks |

### Not done
- **Day 3 (live calendar)** not started: FullCalendar week view, `replanner` skill, plan_changes undo,
  done/missed/partial sessions. The Calendar page is still the Day 1 list.
- Playwright e2e suite (Day 7) not written; browser checks were done by hand.

### Waiting for you
1. **`.env`: `DB_URL` value starts with a duplicated `DB_URL=`** (the line reads `DB_URL=DB_URL=postgresql+psycopg://...`).
   I did not change `.env`. For the run I stripped the prefix in a process variable only. Please delete
   the extra `DB_URL=` so `uv run uvicorn app.main:app` works without the workaround.
2. **`gh` is not on your shell PATH** (installed in `C:\Program Files\GitHub CLI`). Restarting the terminal
   usually fixes it.
3. Review and merge `night/2026-12-03` into `main` yourself (I never merge).

### Known issues
- Web search uses the direct Tavily/Exa APIs; the MCP transport (`MCP_ENABLED=true`) is not wired yet.
- The chat request keeps one DB transaction open while the model runs (fine locally; revisit before hosting).
- Chat history is not reloaded after a page refresh (the thread id is kept, the messages are not shown).
- Calendar API returns some times in UTC and some in local time; the UI shows them correctly, but this
  should be unified in Day 3.
- Red-team SLOs passed on a single run of a non-deterministic model; run `pytest -m live` again before shipping.
  (The live eval was run once by accident early in the night: a few cents of OpenAI usage.)
- `approval_mode = auto` is not used for new plans yet (new plans always ask).
- `npm audit` reports 8 vulnerabilities in dev dependencies (not fixed: `npm audit fix --force` would
  upgrade major versions).

### How to try it
1. Fix item 1 under "Waiting for you".
2. `cd backend && uv run uvicorn app.main:app --reload` and `cd frontend && npm run dev`.
3. Open http://localhost:5173, accept the consent screen, open **Chat**, type e.g. "Run 5 km in 8 weeks"
   or "Plan my sister's wedding on 14 Feb", answer the tap questions, review the plan card, press
   **Add to my calendar**, then open **Calendar**.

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

### Next action (Day 1, done)
**Day 0 first** (`CLAUDE.md` → "Day 0 — Local setup"), then **Day 1 finish on your machine (Claude Code):** run `docker compose up -d db`, `cd backend && uv sync &&
uv run alembic upgrade head && uv run pytest`, start the API and click through `/docs`
(`GET /me`, `POST /goals`, `POST /events`, `GET /calendar/free-slots`). Then `cd frontend && npm install
&& npm run build && npm run test`. Run `uv run ruff check --fix app tests` and fix anything mypy reports.
Set `TEST_DB_OWNER_URL=postgresql://pilot_owner:pilot_owner@localhost:5432/pilot` and run the RLS test.
Fix whatever fails, commit "chore: day 1 verified locally", then start **Day 2** from `CLAUDE.md`.

---

## Next action
**Day 3 — Live calendar** (`CLAUDE.md`): FullCalendar week view on `CalendarPage` (drag, resize, tap a
free slot, Quick event), `skills/replanner.py` with property tests, `plan_changes` preview/approve/undo,
session done/missed/partial with re-planning. First unify calendar times (see Known issues).
