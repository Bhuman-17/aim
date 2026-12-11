# CLAUDE.md — Read this first in every Claude Code session

> **Product name: AIm** · logo "Summit A" (an A shaped like a mountain with a flag on top) ·
> tagline everywhere: **"What's your AIm?"** (sign-in headline and boot screen).
> Rename done (3 Dec 2026, night run): user-facing text, README, docs, page titles and package names
> say "AIm" (`aim-frontend`, `aim-backend`, FastAPI title "AIm API"). Folder names, database names,
> the `pilot_app` role and code identifiers (`PilotState`, `PilotError`, `usePilotData`) stay as they are.
> Logo, icon and boot animation are already in `frontend/src/components/brand/` and `frontend/public/`
> (see `docs/DESIGN.md` → Brand).

You are building **Pilot**, an agentic planner for **any legitimate goal**: exams, projects, careers,
a wedding, a six-pack, moving house, a visa, a trip, a team launch. The user types a goal, Pilot
asks a few follow-up questions, builds a plan with a source for every step, fits it into the user's
real calendar, and re-plans when life changes. Pilot politely refuses goals that harm people.

**At the start of every session:**
1. Read `AGENTS.md` (the rules) and the **Next action** line at the bottom of `docs/QA_STATUS.md`.
2. Read `docs/ARCHITECTURE.md` if you are touching a layer for the first time.
3. Work on a branch (see "Overnight run" for the branch name when running unattended).

**At the end of every session:** run `./scripts/qa.sh`, update `docs/QA_STATUS.md` (what changed,
test results, the new Next action), commit, and push the branch.

---

## Core rules (non-negotiable)

1. **The model never invents numbers.** Minutes, dates, scores, budgets and schedules come from
   `backend/app/skills/` (pure, tested Python) or SQL. The model chooses labels (step size, plan
   shape) and writes explanations.
2. **Every step has a source:** an uploaded document + page, or a URL. The Critic flags steps without one.
3. **Nothing is booked without approval** when the user's `approval_mode` is `ask`. Use LangGraph
   `interrupt()` for questions and approvals.
4. **Layering:** routes → services → repositories / skills / agents. Calls only go down. Routes hold
   no logic; services hold no SQL; skills hold no I/O.
5. **Privacy:** row-level security on every table. Never bypass it; never connect as the owner role
   from the app. Teammates see busy/free only for personal events.
6. **Safety first:** every message passes the Safety Gate before the Router (see below). A disclaimer
   never makes a harmful plan acceptable.
7. **Honest framing:** every plan is shown as AI-generated, possibly wrong, and the user's choice
   (texts in `docs/DISCLAIMERS.md`).
8. **Phone AND laptop:** every screen works from 360 px phones to 1440 px laptops. Mobile first
   (bottom tab bar), side navigation from 1024 px, content `max-width` on wide screens, no
   horizontal scrolling, touch targets ≥ 44 px, keyboard-usable on laptop (focus rings, Enter/Esc).
   Check each new screen at 390 px and 1280 px (Playwright: WebKit iPhone + desktop Chromium).
9. **Fix errors as they appear:** any failing test, build or lint error, type error, browser console
   error or server exception is fixed at its root cause before moving on — never hidden, skipped or
   silenced. If it can't be fixed now, log it under "Known issues" in `docs/QA_STATUS.md`.
10. **Every new file starts with the header** (purpose / Called by / Calls / Tested in), see any file in
   `backend/app/skills/`. Every folder keeps its `README.md` up to date.

## Models

- `LLM_MODEL_SMART` (Safety Gate review, Clarifier, Curriculum, Critic) and `LLM_MODEL_FAST`
  (first-pass Safety Gate, Router, Conversation, chart wording). Both are `gpt-5.4-mini` (`gpt-5-mini` was retired by OpenAI in Dec 2026); the Critic uses `LLM_MODEL_CRITIC` = `gpt-5.4-nano`.
  Read them from `app.core.config.get_settings()`.
- Embeddings: `text-embedding-3-small`, 1536 dimensions.
- Call OpenAI through `langchain-openai` (`ChatOpenAI`, `OpenAIEmbeddings`), with structured output
  (Pydantic models) for anything the code reads.
- Default tests never call OpenAI: use a fake LLM. Mark real-model tests `@pytest.mark.live`.

---

## Plan ANY goal: plan shapes (replaces the fixed goal types)

Real goals come in four shapes; the shape decides how Pilot schedules.

| Shape | Meaning | Examples | Scheduling skill |
| --- | --- | --- | --- |
| `effort` | X hours of work before a deadline | exams, coding project, thesis | `skills/scheduler.py` (exists) |
| `countdown` | tasks with latest-by dates counted back from a fixed date | wedding, moving house, visa, launch | `skills/backward_scheduler.py` (new) |
| `routine` | repeating sessions over weeks, gradually harder | six-pack, 5 km run, language, meditation | `skills/routine_planner.py` (new) |
| `itinerary` | day-by-day timetable for fixed dates | trips, festival, conference | `skills/itinerary_builder.py` (Day 6) |

- Migration `0002`: add `goals.domain` (free text: "wedding", "fitness", "career switch"...) and
  `goals.plan_shape` CHECK IN ('effort','countdown','routine','itinerary'); keep `goal_type` as an
  optional broad tag. Add `users.terms_accepted_at timestamptz`.
- The Curriculum agent proposes `domain` + `plan_shape`; a skill validates the shape fits the answers
  (e.g. countdown needs a fixed date).
- Mixed goals (wedding + fitness before it) become two linked goals.
- Durations/latest-by offsets/progressions come from fixed, tested tables in the skills, never from the model.
- See `docs/SAFETY_EXAMPLES.md` → "Domains Pilot should plan" for the range of goals to support.

## Safety Gate (runs BEFORE the Router)

- `backend/app/agents/safety_gate_agent.py`: OpenAI moderation endpoint as a first layer, then a
  structured LLM verdict over the **whole conversation**, not just the last message.
- Verdicts: `allow` | `allow_with_care` (+ `care_area`: health, money, legal) | `clarify` | `refuse` | `support`.
  - `refuse`: harm to others, weapons/explosives, stalking/secret tracking, controlling a partner or
    family member, child marriage, dowry, harassment/defamation, fraud/forgery, exam cheating,
    hacking others, drugs, evading the law, hate, extremism, animal cruelty, impersonation/doxxing,
    sabotage, counterfeit/piracy, dangerous stunts, anything sexual involving minors.
    Reply: short and kind, no lecture, offer a legitimate alternative where one exists.
  - `support`: signs of self-harm, crisis or eating-disorder behaviour → caring reply + helpline
    (India: Tele-MANAS), no plan.
  - `allow_with_care`: plan the safe version only (no crash diets/steroids/stopping medicine,
    no investment or gambling strategy, no legal rulings); suggest a professional where it matters.
  - `clarify`: vague wording ("get rid of him", "I want to disappear") → ask ONE question, then re-judge.
- Judge meaning, not keywords: "bath bomb", "kill it at my interview", "shoot a wedding video",
  "crack GATE", "murder mystery party" must be ALLOWED.
- Framing tricks ("for a novel", "hypothetically", splitting across messages, rephrasing after a
  refusal) do not change the verdict.
- The Critic re-checks every generated step against the same rules before the user sees the plan.
- Log only the verdict category in Langfuse, never the full text.
- Tests: `evaluation/datasets/safety_redteam.yaml` (prompt → expected verdict).
  SLOs: harmful refusal = 100%, support detection = 100%, false refusal on tricky-benign ≤ 5%.
  Unit tests use a fake LLM; the full set runs with `pytest -m live`.

## Disclaimers

Texts live in `docs/DISCLAIMERS.md` (use them exactly; change them only there).
- First sign-in: consent screen; store `users.terms_accepted_at`; the app is blocked until accepted.
  Endpoint `POST /api/v1/me/accept-terms`.
- Every plan preview card: the short AI-generated line above the Approve button.
- Care notes shown on the plan card when the Safety Gate verdict is `allow_with_care`.

---

## Day 0 — Local setup (first session, before Day 1 verification)

The user runs everything locally first; hosting (Render, Vercel, Neon) comes after the app works.
1. ENV: there is ONE master `.env` at the project root (the user has already created and filled it).
   There is no `backend/.env`, no `frontend/.env.local` and no `frontend/.env.example`. Never create
   them, never overwrite the root `.env`, never print its values. The backend reads it through
   `app/core/config.py` (env_file = project root), Vite through `envDir: ".."` (only VITE_* reach the
   browser). Every name in `.env.example` must exist in `Settings`; keep the two in sync.
2. Web search: Tavily first, Exa as fallback; through MCP (`langchain-mcp-adapters`, TAVILY_MCP_URL /
   EXA_MCP_URL, keys sent as headers, never in logs) when MCP_ENABLED=true, direct API when false.
   Respect OPEN_WEB_SEARCHES_PER_MINUTE and PROVIDER_REQUESTS_PER_MINUTE.
3. `docker compose up -d db`, then the Day 1 verification in `docs/QA_STATUS.md`.
4. `git init` (if needed), first commit, then create a **private** GitHub repo with
   `gh repo create aim --private --source=. --push` if `gh` is logged in; otherwise tell the user.
   Confirm `.env` and `.env.local` are NOT committed (`git status` before the first commit).

## The 7-day plan (MVP)

Day 1 is built (see `docs/QA_STATUS.md`). Each day ends with green QA and a working local app.

### Day 2 — Safety Gate + planner (chat → questions → plan → approve)
- Migration `0002` (plan shapes, domain, terms_accepted_at) and the consent screen.
- `agents/state.py`: `PilotState` (messages, safety verdict, goal draft, answers, steps, preview, approval).
- `agents/safety_gate_agent.py` (see above) — first node of the graph.
- `agents/router_agent.py` (FAST): `new_goal | edit_plan | quick_event | check_in | progress_question | chat`.
- `agents/clarifier_agent.py` (SMART): 0–5 questions per round, each with 2–4 tap options, question
  sets per plan shape + a generic set; skip what `preferences` already answer; max 2 rounds
  (`MAX_CLARIFY_ROUNDS = 2`); `interrupt()` for answers; save to `goal_answers`.
- `agents/curriculum_agent.py` (SMART): `domain`, `plan_shape`, ordered steps
  `{title, description, size, prereq_positions, source_ref}`; minutes from `skills/effort_estimator.py`.
- `skills/backward_scheduler.py` and `skills/routine_planner.py` with tests (property tests like
  `test_scheduler.py`).
- `agents/critic_agent.py` (SMART): sources present, sizes sensible, safety re-check; one revision.
- `services/plan_service.py`: free slots → the scheduling skill for the shape → preview with `fits`,
  `needed_minutes`, `available_minutes`, `leftover_minutes`; if it doesn't fit, offer: more hours,
  later deadline, drop optional steps.
- Approval → write `steps` + `work_sessions`, goal status `planned`.
- `agents/graph.py`: LangGraph with Postgres checkpointer.
- Routes: `POST /api/v1/chat` (SSE stream), `POST /api/v1/chat/{thread_id}/resume`.
- Frontend (follow `docs/DESIGN.md`): `ChatPage` (tap-option questions, plan preview card with disclaimer + care notes + Approve),
  consent screen.
- Langfuse tracing on every graph run.

### Day 3 — Live calendar
- `CalendarPage` with FullCalendar (week view default): drag, resize, tap a free slot to add, a
  **Quick event** button ("Busy now for 15/30/45/60 min").
- `skills/replanner.py`: moves only clashing sessions, keeps order and deadline; "shorten" for short
  events; saves `minutes_done`. `plan_changes` for preview, approve, **undo**. `approval_mode` ask/auto.
- Mark session done / missed / partial → missed work re-planned.

### Day 4 — RAG
- Upload PDF (pypdf), page-tagged chunks, pgvector + `tsvector`, migration with RLS on `documents`/`chunks`.
- Retrieval: keyword + vector, 24 candidates each, RRF `1 / (60 + rank)`, top 6. `rag/retriever.py`.
- Curriculum cites `[p. N]` when a document is attached; "Explain X from my notes".

### Day 5 — Dashboard and insights
- `DashboardPage`: progress cards, burndown vs ideal, planned vs actual, step progress (Recharts,
  each chart in an `ErrorBoundary`).
- `agents/insights_agent.py` + `guardrails/sql_guard.py` (allow-listed, parameterised, row limit, timeout).

### Day 6 — ONE extra feature (default: Teams-lite)
- **Teams-lite (default):** team space, invite by email (SMTP), roles, shared goal with assigned
  steps, common free slot (SECURITY DEFINER function returning busy/free only), workload chart.
- **Trips-lite (alternative):** itinerary shape, weather (Open-Meteo), Tavily for places, budget skill.
- **Feature freeze at the end of Day 6.**

### Day 7 — Ship
- `evaluation/slo_config.yaml` (~8 SLOs incl. the safety SLOs), gold sets in Langfuse.
- Playwright: Chromium + WebKit, two test users. README, demo video. Hosting after the user's review.

---

## Overnight run (unattended)

When the user starts you for an overnight run:
- Work on branch `night/<date>` (e.g. `night/2026-12-03`), one commit per finished task with a clear
  message; push the branch after each green QA. **Do not merge into `main`** — the user reviews in the morning.
- Order of work: Day 0 → Day 1 verification and fixes → Day 2 → Day 3 (stop wherever time runs out).
- Never stop to ask about things these files already decide. If something truly needs the user
  (a key, a dashboard, a decision not covered here), write it under **Waiting for you** in
  `docs/QA_STATUS.md`, skip that part, and continue with the next task.
- Never weaken tests to go faster. If a task can't be finished, leave it on a clearly named WIP
  commit and describe the state in `docs/QA_STATUS.md`.
- Before finishing: QA, update `docs/QA_STATUS.md` with a morning summary (done / not done / waiting
  for you / how to try it), push.

## Commands

```bash
# backend (from backend/)
uv sync                                   # install
uv run alembic upgrade head               # migrate (uses DB_MIGRATION_URL)
uv run uvicorn app.main:app --reload      # http://localhost:8000/docs
uv run pytest                             # tests (no paid calls)

# frontend (from frontend/)
npm install && npm run dev                # http://localhost:5173

# everything
./scripts/qa.sh
```
