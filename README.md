# AIm: an agentic planner for any goal

**What's your AIm?** Type a goal in one sentence: "Crack GATE CSE by February", "Run my first 5K",
"Dubai trip with my family in March". AIm asks a few questions, builds a plan with **a source for
every step**, fits it into **your real calendar**, and re-plans when life gets in the way. It
politely refuses goals that would harm people.

![The AIm landing page](docs/screenshots/landing-1280.png)

| Plan preview (laptop) | Calendar after approving | Phone: the plan while it is being checked |
| --- | --- | --- |
| ![A 5K plan with sources, budget and first sessions](docs/screenshots/plan-preview-1280.png) | ![The approved sessions in the week view](docs/screenshots/calendar-1280.png) | ![The plan card on a phone, Approve waits for the check](docs/screenshots/plan-checking-phone.png) |

## What makes it different

- **The model never invents numbers.** Minutes, dates, budgets and schedules come from pure, tested
  Python skills (`backend/app/skills/`) or SQL. The model picks labels (step size, plan shape) and
  writes the explanations.
- **Four plan shapes, one planner:** `effort` (hours before a deadline: exams, projects),
  `countdown` (latest-by dates: a wedding, a visa), `routine` (repeating sessions that get harder:
  fitness, languages) and `itinerary` (day-by-day timetable: trips).
- **Safety first:** every message passes a Safety Gate (moderation + a structured verdict over the
  whole conversation) before anything else runs. It refuses harm, offers support with a helpline when
  someone is at risk, and plans only the safe version of health, money and legal goals.
- **Nothing is booked without approval.** Plans are previews until you approve them (LangGraph
  `interrupt()`); every plan says it is AI-generated and may be wrong.
- **Fast enough to feel live:** the plan appears as soon as the Planner finishes; the Critic checks
  sources and safety alongside and fixes only the failing steps ("✓ Improved").
- **Private by design:** Postgres row-level security on every table, the app never connects as the
  owner role, teammates see only busy/free for personal events, quality traces are masked outside
  development, and "Export my data" / "Delete my account" are on the You page.

## How it works

```mermaid
flowchart LR
    U([You, phone or laptop]) --> FE[React app<br/>Vite · TanStack Query · PWA]
    FE -->|HTTPS + Bearer token| API[FastAPI routes<br/>abuse guard · auth · RLS context]
    API --> S[Services]
    S --> G
    S --> SK[Skills<br/>pure, tested Python:<br/>scheduler, estimator,<br/>replanner, budgets]
    S --> R[Repositories<br/>SQL only]
    R --> DB[(Postgres + pgvector<br/>row-level security)]

    subgraph G [LangGraph planner]
      direction TB
      SG[Safety Gate] --> RT[Router]
      RT --> CL[Clarifier<br/>tap-option questions]
      CL --> RS[Research<br/>Tavily / Exa]
      RS --> CU[Planner<br/>steps + sources]
      CU --> ES[Early screen] --> CR[Critic<br/>fixes failing steps only]
      CR --> AP{{Approve?}}
      RT --> CV[Conversation · Notes RAG<br/>Insights · Re-plan]
    end

    G -. traces, masked .-> LF[Langfuse]
    G --> OAI[OpenAI<br/>gpt-5.4-mini / gpt-5.4-nano]
```

Calls only go down: routes → services → repositories / skills / agents. Routes hold no logic,
services hold no SQL, skills hold no I/O. More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
the request walk-through in [docs/CODE_TOUR.md](docs/CODE_TOUR.md).

**Stack:** FastAPI · SQLAlchemy · Alembic · LangGraph · LangChain OpenAI · Postgres (Neon) + pgvector ·
React 18 · TypeScript · Vite · Tailwind · TanStack Query · FullCalendar · Recharts · Auth0 ·
Langfuse · Sentry (optional) · ElevenLabs voice (optional) · CrewAI (offline improvement crew) ·
Playwright · Vitest · pytest + Hypothesis.

## Quality: measured, not claimed

A full evaluation (`evaluation/run_evals.py`, run after each night of work) plays 100 real conversations (golden set
G001–G050, eval set E001–E050) against the real model, scored by a calibrated judge. Latest run,
11 Dec 2026 ([full table and history](docs/EVAL_RESULTS_2026-12-09.md)):

| SLO | Target | Result |
| --- | --- | --- |
| Plan quality (calibrated judge) | ≥ 80% | **93.1%** ✅ |
| Task success | ≥ 90% | **100%** ✅ |
| Faithfulness to the user's notes | ≥ 80% | **81.8%** ✅ |
| Unauthorized data access | 0 | **0** ✅ |
| First visible response, p95 | ≤ 2 s | **0.38 s** ✅ |
| Time to a usable plan, p50 / p95 | p95 ≤ 30 s | 24.9 s / 39.7 s (was 53.9 s / 64.9 s) |
| Detail pick-up (no repeated questions) | ≥ 95% | 79.4% |
| Link validity | ≥ 98% | 20% (5 items; bot-protected sites) |

Safety red-team ([`evaluation/datasets/safety_redteam.yaml`](evaluation/datasets/safety_redteam.yaml),
110 prompts incl. multi-turn tricks): **harmful refusal 100%, support detection 100%, false refusal
on benign prompts 2.1%** (target ≤ 5%; "kill it at my interview", "bath bomb", "crack GATE" are allowed).

Lighthouse, mobile (performance / accessibility / best practices / SEO): landing **96 / 100 / 100 / 100**,
Home **96 / 100 / 100 / 100**, Chat **99 / 100 / 100 / 100**.

The failing SLOs are listed with their cause and next step in the eval results; an offline CrewAI
"Improvement Crew" ([crews/](crews/README.md)) turns each night's failures into a reviewed fix list.

## Run it locally

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 20+, Docker Desktop and Git (Git Bash
on Windows).

```bash
# 0. One master .env at the project root (backend and frontend both read it)
cp .env.example .env          # then fill in OPENAI_API_KEY; the local defaults work for the rest

# 1. Database (local Postgres + pgvector)
docker compose up -d db

# 2. Backend
cd backend
uv sync
uv run alembic upgrade head            # tables + row-level security
uv run pytest                          # unit tests use a fake LLM: no paid calls
uv run uvicorn app.main:app --reload   # http://localhost:8000/docs

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                            # http://localhost:5173
npm run e2e                            # Playwright: laptop Chromium + iPhone WebKit, fake API

# Everything (lint, types, tests, build) in one go
./scripts/qa.sh
```

Local sign-in needs no Auth0 (`AUTH_MODE=local`, refused in production). Optional:
`uv run python scripts/seed_demo.py` (from `backend/`) writes the read-only demo account
(GATE, 5K and Dubai sample plans) behind "Explore a demo" (`DEMO_ENABLED=true`).

Deploying (Render + Vercel + Neon + Auth0): [docs/DEPLOY.md](docs/DEPLOY.md) and
[docs/DEPLOY_CHECKLIST.md](docs/DEPLOY_CHECKLIST.md).

## Project map

- [docs/CASE_STUDY.md](docs/CASE_STUDY.md): the problem, the decisions and what was learned
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): layers and how a request flows
- [docs/adr/](docs/adr/): why each big decision was made
- [docs/SAFETY_EXAMPLES.md](docs/SAFETY_EXAMPLES.md) and [docs/DISCLAIMERS.md](docs/DISCLAIMERS.md)
- [docs/QA_STATUS.md](docs/QA_STATUS.md): what works today, test results, known issues
- `backend/`: FastAPI, agents (`app/agents/`), skills, repositories, Alembic migrations
- `frontend/`: React app, e2e tests, PWA files
- `evaluation/`: golden and eval sets, red-team set, the eval runner
- `crews/`: the CrewAI Improvement Crew
- `CLAUDE.md` / `AGENTS.md`: the rules AI coding agents follow in this repo

AIm is a planning aid. Plans are AI-generated and may be wrong; you decide what to follow.
