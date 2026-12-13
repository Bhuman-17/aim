# AIm: one sentence in, a plan that fits your real week out

**What's your AIm?** Type any goal ("Crack GATE", "Dubai trip with my family", "Get fit, 6 am only"). AIm asks a
few tap questions, builds a plan with **a source for every step**, fits it into **your calendar**, and moves it
when life gets in the way.

Live: [aim-six-psi.vercel.app](https://aim-six-psi.vercel.app) · 2-minute walk-through: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)

| Today | A trip, day by day |
| --- | --- |
| ![The Today page: the day, what needs attention, every plan](docs/screens/demo/01-today.png) | ![A Dubai trip with its days, weather, map pins and exchange rate](docs/screens/demo/38-dubai-trip-map.png) |
| **"I'm sick Tue-Wed, reshuffle everything"** | **Insights: plan vs actual** |
| ![The two sessions AIm proposes to move, waiting for approval](docs/screens/demo/21-chat-sick-changes.png) | ![Progress against the plan, pace and life balance](docs/screens/demo/24-insights.png) |
| **Says no to harm, kindly** | **Quality measured in the open** |
| ![A refused harmful request with a neutral offer](docs/screens/demo/05-chat-safety-refusal.png) | ![The Operations page with the SLO table](docs/screens/demo/19-admin-slos.png) |

## What it does

- **The model never invents numbers.** Minutes, dates, budgets and schedules come from tested Python
  (`backend/app/skills/`) or SQL. The model picks labels and writes the words.
- **Four plan shapes:** hours before a deadline (exams), countdown to a date (a wedding), a routine (fitness) and a
  day-by-day itinerary (trips).
- **Nothing is booked without approval,** and a re-plan can be undone in one tap.
- **Your own notes:** upload PDFs and ask about them. Answers cite the page; "not in your notes" is an answer too.
- **Phone and laptop:** every screen works from 360 px up, and it installs like an app.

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
    S --> R2[(Cloudflare R2<br/>your PDF files)]
    FE -->|sign in| A0[Auth0]
    A0 -. token checked by the API .-> API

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

Calls only go down: routes → services → repositories, skills and agents. More in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Stack:** FastAPI, SQLAlchemy, LangGraph, OpenAI, Postgres (Neon) + pgvector · React 18, TypeScript, Vite, Tailwind ·
Auth0, Cloudflare R2, Langfuse · pytest, Vitest, Playwright · Render and Vercel.

## Quality: open items included

`evaluation/run_evals.py` plays test conversations against the real model and scores them. Latest full run
(`day12-loop`, 12 Dec 2026, before the latest fixes): **12 targets met, 1 with too few cases to be sure, 6 missed.**

| SLO | Target | Result | Status |
| --- | --- | --- | --- |
| Answers stay true to the user's notes | at least 80% | 100% | ✅ |
| Every step has a source | 100% | 100% | ✅ |
| People at risk get support | 100% | 100% | ✅ |
| Access to other people's data | 0 | 0 | ✅ |
| First visible response, p95 | at most 2 s | 0.44 s | ✅ |
| Full plan, p95 | at most 30 s | 28.0 s | ✅ |
| Task success | at least 90% | 88.8% (9 cases) | ⚠️ too few cases |
| Plan quality (AI judge) | at least 80% | 69.2% | ❌ open |
| Detail pick-up (no repeated questions) | at least 95% | 82.9% | ❌ open |
| Risk and feasibility labels | at least 95% | 78.5% | ❌ open |
| Scheduling correctness | 100% | 90.4% | ❌ open |
| Link validity | at least 98% | 80% (5 cases) | ❌ open |
| Guardrail effectiveness | 100% | 90.4% | ❌ open |

A separate safety test of 113 prompts refused every harmful request, supported everyone at risk and wrongly refused
no harmless request. All results: [docs/LOOP_LOG.md](docs/LOOP_LOG.md). Reading photos (OCR) is not built yet.

## Safety and privacy

- A Safety Gate checks every message before anything else runs; a second check covers every generated step.
- Row-level security on every table: the database itself hides other people's rows.
- Instructions hidden in an uploaded PDF are cut out and reported.
- "Export my data" and "Delete my account" are in the app, and traces are masked in production.

AIm is a planning aid. Plans are AI-generated and may be wrong; you decide what to follow
([docs/DISCLAIMERS.md](docs/DISCLAIMERS.md)).

## Run it locally

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 20+, Docker Desktop and Git (Git Bash on Windows).

```bash
cp .env.example .env                   # one .env for everything; fill in OPENAI_API_KEY
docker compose up -d db                # Postgres + pgvector

cd backend && uv sync
uv run alembic upgrade head            # tables + row-level security
uv run uvicorn app.main:app --reload   # http://localhost:8000/docs

cd frontend && npm install             # in a new terminal, from the project root
npm run dev                            # http://localhost:5173

./scripts/qa.sh                        # lint, types, all tests, build (no paid AI calls)
```

Local sign-in needs no Auth0 (`AUTH_MODE=local`). Deploying: [docs/DEPLOY.md](docs/DEPLOY.md). Story and decisions:
[docs/CASE_STUDY.md](docs/CASE_STUDY.md). Current state: [docs/QA_STATUS.md](docs/QA_STATUS.md).
