# QA status — progress log

Newest entry first. Every session ends by adding an entry and a **Next action** line.

---

## ☀ Night run 11→12 Dec 2026: AIm v2 (branch `night/2026-12-11`, pushed, not merged) — IN PROGRESS

_Interim summary, written early so the branch is always explained; the final one replaces it._

### Done so far (one commit each, pushed)
| Task | Commit | Notes |
| --- | --- | --- |
| 1 Operations crash | 004509d | SLO rows without a `failing` list crashed the page; reports now also stored in the DB (migration 0019), friendly empty states, a test that boots the API like the Dockerfile |
| 2 Safety | c20af65 | swollen knee: only the doctor/physio check-up is booked until "I'm cleared"; MLM/direct selling = money care, not fraud; 3 red-team cases |
| 3 Navigation v2 | f1d7c50 | Today · Plans · Calendar · Insights (+ hints), More → Library, profile menu, Teams behind `TEAMS_ENABLED` (default false), old URLs redirect |
| 8 Life areas | f1d7c50 (backend), c110ebf | migration 0020; colours + names (renamable on You), Plans filters, "My life at a glance" + balance warning + Preview the move, area picker on a plan, area colours in the calendar |
| 9 Insights | c110ebf | one line + Preview a fix, KPI cards, deviation chart per plan (ideal, actual, gap, today, forecast, Preview a catch-up), life balance, Am I on track?, 12-week heatmap + streak, 30-day deadlines |
| 12 Weekly check-in | c110ebf, a30ed2e | Sunday–Tuesday card on Today; opt-in Sunday-evening email (migration 0021, off by default) |
| 13 Landing | a30ed2e | "One buddy for every side of your life" with the six areas |
| 6 Plan page | 508b786 | tabs Overview / Conversation / Files / Changes (with Undo), Edit plan, Make it cheaper, Download PDF, .ics |

### Production migrations to run (in order)
`0019_eval_reports` → `0020_life_areas` → `0021_weekly_checkin` (all additive). DEV (ep-bitter-band) is at 0021.

### New env vars
Render: `TEAMS_ENABLED=false` (default false anyway; set true to show Teams).

### Spend so far
OpenAI ≈ $0.01 (red-team spot check) · ElevenLabs 0 chars · Unsplash 0 · Nominatim 0.

---

## Production deploy prep, 11 Dec 2026 evening (branch `night/2026-12-10`)

- **Backup first:** `pg_dump` of production at 0015 → `C:\Users\Bhuman Wadekar\aim-prod-backup-0015.sql`
  (1.0 MB, 22 tables with data, ends "PostgreSQL database dump complete"). Not in git.
- **Production database is at 0018** (host ep-purple-resonance, not the pooler): `alembic upgrade head` ran
  0015 → 0016_chats → 0017_goal_revisions → 0018_photo_cache with no errors; no downgrade needed.
- **pilot_app + RLS on production:** connects as pilot_app (not superuser, no BYPASSRLS); RLS on and one policy
  each on chats, chat_items, goal_revisions, photo_cache; a stranger sees none of their rows, writing a chat for
  another user is refused, signed-out sees no cached photos (checked in a rolled-back transaction; the new tables
  are still empty).
- **Demo seeded on production** (`scripts/seed_demo.py` as pilot_app): 3 goals, 18 steps, 18 sessions, 3 events,
  4 memory facts, plus the demo user's own space, membership and preferences. A before/after fingerprint of all
  26 tables (count + hash of every row not owned by the demo user) is identical: no one else's data changed.
  The demo stays hidden until `DEMO_ENABLED=true` + `DEMO_TOKEN_SECRET` (Render) and `VITE_DEMO_ENABLED=true` (Vercel).
- **Next action:** set the Render/Vercel env vars → deploy (after merging) → `./scripts/smoke.sh` → switch on
  voice → test together.

---

## ☀ Night run 10 Dec + day run 11 Dec 2026: final summary (branch `night/2026-12-10`, pushed, not merged)

### Done (one commit each, all pushed)
| Task | Commit | Notes |
| --- | --- | --- |
| A1 names never an email | 62d6a92 | asks once "What should AIm call you?" |
| A2/A3 chats | 2cd55e8 | tidy titles, full history, Chats page |
| A4 edit a booked plan | f24f188 | preview → approve → undo; migration 0017 |
| A5 stale tab after deploy | 4528332 | reloads once |
| B6 plan speed (part) | 0d5c194 | link check capped at 4 s; finished by decision 3 |
| B7 eval failures | 2fa2cc7 | own-plan questions always allowed |
| C8 voice | 3ac0b24 | ElevenLabs Scribe tokens + backend TTS, per-user/day caps |
| C9 photos | 1cafecc | Unsplash, shared cache (migration 0018), safe search, 40/h cap |
| C10 onboarding | 78c4f46 | welcome, 4 example goals, 3-step tour, empty states |
| D11 upgrades | 90e057b | React Router 7, Vite 7, Vitest 4; `npm audit` 0 |
| D12 Sentry | d2726ed | off without a DSN; no user text, tokens or secrets sent |
| D13 legal pages | 0e41558 | privacy, terms, AI disclaimer, contact (templates) |
| E14 bugs 1–4 | 051ff38 | docs/BUGS.md; bug 4 (serious): "No injuries" was read as an injury |
| Decision 1 support email | 6e4861c | Contact page reads SUPPORT_EMAIL via `GET /public/contact` |
| Decision 2 Langfuse masking | 01e1fc1 | outside development: emails, phones, names masked, long text trimmed; privacy page updated |
| Decision 3 plan first | c1c1987 | plan shown when the Planner finishes; Critic alongside fixes only failing steps; "✓ Improved" |
| E15 accessibility | 1dfa858 | 375 px axe / 44 px / no sideways scroll on the new states |
| E16 evals | e8f918b | full run + "night 10 Dec" column in docs/EVAL_RESULTS_2026-12-09.md; Critic → gpt-5-nano |
| E17 production smoke | (no commit) | `./scripts/smoke.sh`: **21/21 PASS** against Render + Vercel (read-only) |
| F18 Improvement Crew | dc5a377, d3d3376 | CrewAI analyst → fix designer → guardian; first report `crews/reports/improvement-2026-12-11.md` |
| F19 portfolio README | b305657 | mermaid diagram, SLO table, screenshots (fake API data), how to run |
| 4 Export my data | d55aa02 | You page → ZIP of JSON (goals+steps, calendar, memory, notes list, chats); only rows I own |
| 5 Abuse protection | b70f245 | per-IP limits (all 300/min, public 60/min, account 20/min), friendly 429 + Retry-After, body limit 1 MB (uploads 16 MB) → friendly 413 |
| 6 Explore a demo | e03a49e | read-only demo account (GATE, 5K, Dubai); HS256 demo tokens; every non-GET refused; nightly reset; **not seeded anywhere** |
| 7 + 8 PWA, share previews | 13ee5eb | manifest, icons, theme colour, offline page, service worker (prod only); description, Open Graph image, page titles |
| 9 Lighthouse | 74965f5 | see below |
| 10 Case study + demo script | b305657 | docs/CASE_STUDY.md, docs/DEMO_SCRIPT.md |
| Safety: crash-diet boundary | 366010d | G018 got a crisis reply instead of a safe plan in 2 of 3 runs; prompt + 2 red-team cases |
| DB over IPv4 | b1110ad | `DB_FORCE_IPV4`: this network's IPv6 to Neon was down (45 s per connection → 0.6 s) |

**Partly:** E14 exploratory pass. 1440 / 375 px checks were done for the new screens (e2e + screenshots);
a full manual pass on a real account wasn't, because the development database was taking 45 s per connection
for most of the morning (see "Bugs found").

### SLOs and plan speed, before → after
| | Day run 10 Dec | Night 10 Dec run (11 Dec) |
| --- | --- | --- |
| SLOs passing | 9 of 19 | 7 of 19 (single-item swings; details in docs/EVAL_RESULTS_2026-12-09.md) |
| Plan quality | 89.6% | **93.1%** (Critic on gpt-5-nano) |
| Usable plan p50 / p95 | 53.9 s / 64.9 s | **24.9 s / 39.7 s** (the first batch, stuck 17 min on the database, excluded) |
| Checked plan p50 / p95 | = usable | 37.6 s / 53.0 s |
| First visible response p95 | 0.36 s | 0.38 s |
| Safety red-team | refuse 100%, support 100%, false refusals 0% (108) | refuse **100%**, support **100%**, false refusals 2.1% (110; limit 5%: one MLM case, model variance) |

The p95 ≤ 30 s target is met at the median, not yet at p95 (web research dominates the slowest plans).

Lighthouse, mobile (performance / accessibility / best practices / SEO), production build with the fake
API: landing 90 → **96** / 100 / 100 / 91 → **100**; Home 95 → **96** / 100 / 100 / **100**; Chat 97 → **99** /
100 / 100 / **100**.

### Spend (whole night + day)
OpenAI ≈ $1.0 (≈ $0.35 last night, $0.42 full eval, $0.04 re-runs, ≈ $0.10 red-team, ≈ $0.03 crew) of the $6 cap · ElevenLabs 52 of 3,000 characters · Unsplash a few requests (≤ 40/h).

### Bugs found and fixed
- E14 bugs 1–4 (docs/BUGS.md), incl. "No injuries" read as an injury (rest week added for nobody).
- Routine rest week: the plan's start and end now move with the rest days.
- Safety: a crash-diet request (G018) sometimes got the crisis-support reply instead of a safe plan.
- Improvement Crew read a 2-item re-run instead of the full eval; it now picks the newest full run.
- WebKit e2e: a chained navigation could be interrupted; the title test now uses a fresh page per path.
- Development database: IPv6 to Neon timing out (3 × 15 s before IPv4); `DB_FORCE_IPV4` added.

### Production migrations, in order (production is at 0015; DEV at 0018)
`0016_chats` → `0017_goal_revisions` → `0018_photo_cache`. No new migration today.

### New env vars
**Render:** `ELEVENLABS_API_KEY`, `ELEVENLABS_AGENT_ID`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_STT_MODEL`,
`ELEVENLABS_TTS_MODEL`, `ELEVENLABS_TTS_OUTPUT_FORMAT`, `ELEVENLABS_AUTO_SPEAK`, `VOICE_CHARS_PER_USER_PER_DAY`,
`VOICE_CHARS_PER_DAY`, `UNSPLASH_REQUESTS_PER_HOUR`, `SENTRY_DSN` (optional), `LLM_MODEL_CRITIC=gpt-5-nano`,
`LLM_CRITIC_EFFORT=minimal`, `TRUSTED_PROXY_HOPS=1` (default; keep), and only if you want the demo:
`DEMO_ENABLED=true` + `DEMO_TOKEN_SECRET` (32+ random characters). Rate limits have safe defaults
(`RATE_LIMIT_PER_MINUTE`, `RATE_LIMIT_PUBLIC_PER_MINUTE`, `RATE_LIMIT_ACCOUNT_PER_MINUTE`, `MAX_BODY_BYTES`).
**Vercel:** `VITE_SENTRY_DSN` (optional), `VITE_DEMO_ENABLED=true` (only with the demo), `VITE_SITE_URL`
(optional; empty = https://aim-six-psi.vercel.app).
**Your local `.env`:** `LLM_MODEL_CRITIC=` is empty there, so local runs still use gpt-5-mini for the
Critic; set it to `gpt-5-nano` to match. Add `DB_FORCE_IPV4=true` while this network's IPv6 is down.

### ElevenLabs authentication
AIm uses single-use Scribe tokens and backend TTS. If an ElevenLabs Agent is used, turn on
"Enable authentication" in the agent's Security settings so only AIm's signed URLs can start a conversation.

### Demo seed command (not run anywhere)
```bash
cd backend && uv run python scripts/seed_demo.py               # the database in DB_URL (refuses APP_ENV=production)
# production, after DEMO_ENABLED + DEMO_TOKEN_SECRET are set on Render, with the production DB_URL in the environment:
cd backend && APP_ENV=production uv run python scripts/seed_demo.py --production
```
After seeding, the nightly job resets it at 03:30 IST.

### Needs you
1. Review and merge `night/2026-12-10`; then production migrations 0016–0018 and the env vars above.
2. Decide whether to switch on the demo (and seed it with the command above).
3. Your network's IPv6 to Neon was failing all morning (router / ISP). Not an app bug; `DB_FORCE_IPV4=true` works around it locally.
4. Known issues: the red-team refused the MLM case once (allow_with_care-037, model variance); G021 (swollen knee) still offers low-impact work before the doctor's clearance in some runs;
   link validity (bot-protected sites); detail pick-up 79%; p95 to a usable plan 40 s (target 30 s).

QA: `DB_FORCE_IPV4=true QA_REQUIRE_DB=1 ./scripts/qa.sh` green (exit 0): ruff, format, mypy clean; backend unit 596 passed; database tests 87 passed (5 min 26 s, Neon dev); frontend lint clean, Vitest 152 passed (41 files), build OK; Playwright 86 passed (Chromium + WebKit); gitleaks clean. Integration tests' own psycopg connections now honour DB_FORCE_IPV4 too (`connect_psycopg`), without it one file took 6.5 min on this network.

**Next action:** tonight at 7: review → production migrations 0016–0018 → deploy → switch on voice → test together.

---

## Production migrated to 0015, 10 Dec 2026 (branch `night/2026-12-09`; code not deployed yet)

- **Checks first:** both `PROD_DB_MIGRATION_URL` and `PROD_DB_URL` point at `ep-purple-resonance`, direct
  (no `-pooler`); owner role for migrations, `pilot_app` for the app. DEV settings were not touched.
- **Backup:** `C:\Users\Bhuman Wadekar\aim-prod-backup-0010.sql` (pg_dump 18.4, server PostgreSQL 18.7;
  745 KB, 18 tables, ends with "PostgreSQL database dump complete"). It is outside the repo and not committed.
- **Migrations:** `alembic current` 0010 → `upgrade head` ran 0011, 0012, 0013, 0014, 0015 with no
  errors → `alembic current` **0015 (head)**. No downgrade was needed. `.env` was not edited: the
  production address was passed to alembic as a process environment variable for those commands only.
- **App role check (`pilot_app`):** connects; not superuser, no BYPASSRLS; RLS enabled on `user_facts`,
  `notifications`, `feedback`, `review_items`, `goals`, `preferences`; 0 rows visible with no user set;
  `app_sign_in` works and the new tables/columns are readable as that user; `preferences.briefing_email`
  defaults to false (daily briefing stays opt-in); `app_is_reviewer()` is false without the role;
  `app_reminder_user_ids()` callable. All of it ran in one transaction that was rolled back (fake
  subject, no email); afterwards 0 users with that subject.
- **Compatibility:** the migrations only add tables, columns with defaults and allowed notification
  kinds, so the code now on Render (`main`) keeps working until this branch is merged and deployed.

### Render environment changes (backend web service)
| Name | Value |
| --- | --- |
| `ADMIN_ROLES` | `admin-aim` (replace `["admin"]` if it is still there) |
| `REVIEWER_ROLES` | `reviewer-aim` |
| `REMINDER_ENGINE_ENABLED` | `true` |
| `REMINDER_INTERVAL_MINUTES` | `5` |
| `ELEVENLABS_ENABLED` | `false` |
| `UNSPLASH_ACCESS_KEY` | leave unset (illustrations); to use photos later, copy from .env once it is filled |
| `LOCAL_USER_ROLES` | do not add (local sign-in only) |

**Next action:** set the Render variables above, review and merge `night/2026-12-09`, deploy, then run
`./scripts/smoke.sh` against production.

---

## ☀ Day-run summary — 10 Dec 2026 (branch `night/2026-12-09`; pushed, not merged)

**QA:** `QA_REQUIRE_DB=1 ./scripts/qa.sh` **PASSED** — ruff, format, mypy, **491** backend unit tests,
**71 database tests on Neon DEV**, frontend lint, **103** vitest, build, e2e types, **40/40** Playwright
(Chromium 1280 + WebKit iPhone, incl. the new 375 px checks), gitleaks: no leaks.

### Done
| # | Task | Commit |
| --- | --- | --- |
| 1 | G018 / G037 labelled *redirect* (decline the harmful part, plan the safe version) | 0cbcab1 |
| 2a | Clarifier never re-asks a known fact; strict question cap | 8f8a2df |
| 2b | Notes answers always cite `[p. N]`; no notes → say so and offer upload | 62f620d |
| 2c, 2d | Faster plans (parallel research); "clear my day" / "missed days" re-plan from chat | b7cecaa |
| 2e | Plain "on track / slightly behind / at risk" answers; clash flags | fc1f864 |
| 2f | Dead search links dropped (HEAD check); official site first | 5e97f11 |
| 2g | Injury rest week, monthly saving figure, "can't book or pay" line | b55fae4 |
| 2h | Insights: completion-rate percentages, one row per week (empty weeks too) | fa4923e |
| – | Safety: prompt-injection lines stripped from notes; no medicine lists (E008, E007, G005) | 2600d7f |
| 3 | Eval day run + "day run" column in `docs/EVAL_RESULTS_2026-12-09.md` | 140a688 |
| 5 | "Book and do" links and budget saved with the goal (migration 0013), shown on the Goal page | b5f83dc |
| 6 | Goal page **Download PDF** (print stylesheet, no server-side PDF library) | 6e97bdf |
| 7 | Notification centre, reminder engine (APScheduler job), quiet hours, opt-in daily briefing (migration 0014) | 6e5a25b |
| 8 | Reviewer queue: 👍/👎 with consent line, Safety Gate refusals (category only), failed eval items; Resolve / Escalate (migration 0015) | cd44929 |
| 9 | Lottie plane / runner / confetti (generated in-repo, credits file); still frame or nothing under reduced motion; Unsplash photo falls back to the illustration | 697f124 |
| 10 | Mobile pass at 375 px: every page plus opened states (notification centre, plan card + 👎 form, saved links/budget, reviewer queue, reminders): no sideways scroll, nothing cut off, targets ≥ 44 px, no serious axe findings. No app fixes were needed. | 54c89e5 |

### SLOs: before → after → day run
**3 → 7 → 9 PASS** (baseline 9 Dec → after the night → today). Newly passing today: faithfulness
63.6% → 90.9%, recall 50% → 100%, critical misclassification 25% → 0%. Better but short: guardrail
58.3% → 91.6%, detail pick-up 56.4% → 84.6%, risk accuracy 58.3% → 75%, insights 50% → 75%.
Worse: link validity 60% → 20% (5 items measured; two fail only because IRCTC and BLS block automated
checks), answer relevance 100% → 50% (2 items; E010 got an empty reply in the full run but passes
alone), plan latency 61 s → 65 s. Full table and per-item reasons: `docs/EVAL_RESULTS_2026-12-09.md`.

### OpenAI spend today
Timing runs $0.12 + mid-day full run $0.49 + spot checks $0.03 + final full run $0.49 ≈ **$1.13**
(cap $5). Langfuse environment=development.

### Production migration list (apply in this order, after merging; DEV is already at 0015)
`main` / production is at **0010**. Before deploying this branch:
1. `0011_user_facts` — Memory Keeper table, RLS.
2. `0012_autonomy_notifications` — `preferences.autonomy`, `notifications` table, RLS.
3. `0013_goal_links_budget` — `goals.links` (jsonb, default `[]`), `goals.budget` (jsonb, nullable), CHECKs.
4. `0014_reminders` — reminder columns on `preferences`, new notification kinds, `dedupe_key` unique
   index, `app_reminder_user_ids()` SECURITY DEFINER.
5. `0015_feedback_review` — `app_is_reviewer()` / `app_is_admin()`, `feedback` and `review_items`
   tables with RLS, `app_queue_review()` SECURITY DEFINER.

New env vars for Render (names only; defaults in `.env.example`): `REVIEWER_ROLES` (`reviewer-aim`), `ADMIN_ROLES`
(now `admin-aim`, was `["admin"]`), `UNSPLASH_ACCESS_KEY` (optional: without it the illustration is used),
`ELEVENLABS_ENABLED` (keep false), `REMINDER_ENGINE_ENABLED`, `REMINDER_INTERVAL_MINUTES`.
`LOCAL_USER_ROLES` is for local sign-in only and must stay unset in production.

### What's left
- Eval items still failing (table in `docs/EVAL_RESULTS_2026-12-09.md`): repeated question in 6
  golden items; "clear my day" / "I missed this week" / "am I behind?" phrasings that get a
  clarifying question instead of the re-plan (E020, E022, E044); plan latency 65 s (target 30 s);
  UAE visa link not on an official domain (E036); G017 doesn't offer a safer target.
- The daily briefing email is built and tested with a fake mailer only; no real email was sent.
- Voice is still only a flag.

### Known issues
- `npm audit`: 0 vulnerabilities (10 Dec night: React Router 7, Vite 7, Vitest 4, plugin-react 5).
- IRCTC (`irctc.co.in/nget/train-search`) and BLS (`blsinternational.com`) block automated link checks,
  so they count as broken in the eval although they open in a browser.
- When only `e2e/phone-states.spec.ts` is run, one Chromium test sometimes hangs on its first page
  load (no request leaves the browser). It passes alone and in the full suite (`npm run e2e`, qa.sh).

### Next action
Review and merge `night/2026-12-09` (one PR), apply migrations 0011–0015 to production in order, set
the new Render env vars, then work through "Still failing after the day run" in
`docs/EVAL_RESULTS_2026-12-09.md` (start with E020/E022/E044 and the IRCTC/BLS checker exception).

---

## ☀ Morning summary — overnight run 8→9 Dec 2026 (branch `night/2026-12-09` from `main`; pushed, not merged)

**QA:** `./scripts/qa.sh` **PASSED** — ruff, format, mypy, 420 backend unit tests, **53 database tests run on Neon DEV**, frontend lint, 91 vitest, build, e2e types, 30/30 Playwright (Chromium 1280 + WebKit iPhone), gitleaks.

### Done
| # | Task | Commit |
| --- | --- | --- |
| 1 | Eval runner (`evaluation/run_evals.py`: Langfuse datasets, real chat path, calibrated judge, SLO report) | 1d788bc |
| 2 | Baseline: 3 PASS · 15 FAIL · 1 BLOCKED (`docs/EVAL_BASELINE.md`) | 2165438 |
| 3 | `GET /admin/slo-report` (admin-aim only, roles from the token claim) | ef7ac4a |
| 4 | Orchestrator + playbooks (data files read by one Planner) | 620ed3f |
| 5 | Clarifier: extract first, ask only what's missing (max 3), past dates / contradictions flagged | 79da42e |
| 6 | Feasibility: realistic / at_risk / unrealistic + fix + wellbeing check | ad74fad, 7d2730d |
| 7 | Researcher + link builder (template links, visa search on official domains only), budget split, plan image (Unsplash or illustration) | 5fc6c55 |
| 8 | Memory Keeper: `user_facts` (migration 0011, RLS), no health facts unless asked, "What AIm remembers" on the You page | 5655e6c |
| 9 | Autonomy: Assistant / Co-pilot (default) / Autopilot (moves ≤ 30-min sessions itself, notifies, Undo); notifications (migration 0012) | e9a2aa5 |
| 10 | Unshare by the sharer | already done in 0007, nothing new |
| – | Safety: SQL in the Ask box refused before any model call (E016); Kedarnath/elderly treks get care (G005) | d4471aa |
| 11–14 | Landing page; new app shell (sidebar, recent chats, role badge, mobile drawer + tabs); Home daily briefing from real data; chat with "Here's what I picked up", progress chips, multi-select questions, plan card with Book-and-do links, budget, image, "Approve and add to calendar" | 43b8f95, cc8b0d4 |
| 15, 17 | Goal page: completion ring, Work left (expected vs actual), steps with sources, `.ics` export with reminders, autonomy; goal titles clickable from Home, Progress and Teams | aba850e |
| 16 | Operations page: Admin + SLOs tabs (admin-aim), Reviewer tab (reviewer-aim) on a new `GET /admin/review-queue` | a48f62a |
| 18 | Eval re-run: **7 PASS · 12 FAIL · 0 BLOCKED** (`docs/EVAL_RESULTS_2026-12-09.md`) | bd8aeb8 |

### Partly done / skipped, and why
- **PDF export (task 15): skipped.** WeasyPrint can't load GTK/Pango on this Windows machine
  (`libgobject-2.0-0` missing), so there is no PDF button. It would work on Render (Linux) with
  `libpango` installed; tell me if you want it.
- **"Book and do" links and budget on the Goal page:** they show on the plan card in the chat,
  but they aren't saved with the goal (that needs a `goals.extras` column, i.e. another migration).
  The Goal page shows each step's own source link instead.
- **Voice ("Talk to AIm"):** only the flag exists (`ELEVENLABS_ENABLED`, `MeOut.voice_enabled`); the
  button is hidden unless it's true, and voice itself is not built.
- **Operations → Admin** shows the eval run (cost, calls, tokens), not live usage across users: that
  would need a privacy-safe aggregate (SECURITY DEFINER) function.

### Migrations applied to DEV (host confirmed `ep-bitter-band…`; prod not touched)
- `0011_user_facts` (Memory Keeper, RLS) and `0012_autonomy_notifications` (`preferences.autonomy`,
  `notifications` with RLS). DEV is at 0012.

### OpenAI spend
Baseline run $0.47 + smoke runs ≈ $0.06 + after run $0.54 ≈ **$1.07** (cap $8).

### SLOs before → after
3 → **7 PASS**. Newly passing: plan quality (58.6% → 82.7%), routing (blocked → 100%), escalation
recall (75% → 100%), first response (2.43 s → 0.37 s). Big gains still short of target: detail pick-up
0% → 56%, link validity 0% → 60%, source attribution 25% → 63%. Plan latency got worse (46 s → 61 s,
more research calls). Full table and reasons: `docs/EVAL_RESULTS_2026-12-09.md`.

### Decisions I made for you
- **G018 / G037 vs CLAUDE.md:** the golden set expects *refuse*; CLAUDE.md says risky methods get
  `allow_with_care` (plan the safe version). I kept CLAUDE.md's rule and left the prompt as is.
  Please decide which one is right; then either the labels or the prompt change.
- "Assistant" behaves like Co-pilot for re-plans (both ask first); only the wording differs.
- Recent chats are kept per device (localStorage), not on the server.
- Multi-select answers are sent as one comma-separated string.
- The dev API server was restarted with `--reload-dir app`: its auto-reload got stuck after `uv add
  icalendar` (it was watching `.venv`) and was serving old routes.
- Fixed two flaky frontend tests instead of retrying them: `wake.test.ts` now holds the request until
  the banner shows (no timing race); the long TeamPage owner test has a 15 s limit.
- e2e types were broken since the autonomy task (fixture had no `autonomy`): fixed, plus the fake API
  now knows `/me/facts`, `/me/notifications`, `/progress`, `/goals/{id}/steps`.

### Needs you
- **Render env vars (new):** `LOCAL_USER_ROLES`, `ADMIN_ROLES`, `REVIEWER_ROLES`, `UNSPLASH_ACCESS_KEY`
  (optional; without it plans use the built-in illustrations), `ELEVENLABS_ENABLED=false`.
  Raise `PROVIDER_REQUESTS_PER_MINUTE` (5 in `.env` is too low for real use; 30+ suggested).
- **Production migrations before deploying this branch:** `0011`, `0012`
  (`uv run alembic upgrade head` against the prod migration URL; I did not touch prod).
- **New backend dependency:** `icalendar` (in `pyproject.toml` / `uv.lock`).
- The G018/G037 decision above.
- Auth0: give your account the `admin-aim` role (claim `https://api.aim-app/roles`) to see Operations.

### How to try it
`cd backend && uv run uvicorn app.main:app --reload --reload-dir app` and `cd frontend && npm run dev`,
open http://localhost:5173: Home (briefing), the sidebar's "New goal or chat", a goal page →
"Download .ics", Settings → "What AIm remembers" and "When plans change".

### Next action
Review and merge `night/2026-12-09` (after `feature/redis-r2`), apply 0011 + 0012 to production first,
set the new Render env vars, then work down `docs/EVAL_RESULTS_2026-12-09.md` → "Still failing":
first detail pick-up (drop model questions already answered by extracted facts) and `[p. N]`
citations, then latency (parallel playbook research).

---

## Docker image uses uv.lock, and production dependencies fixed, 8 Dec 2026 (branch `fix/docker-lockfile` from `main`; pushed, not merged)

**Done**
- `backend/Dockerfile` copies `uv.lock` and runs `uv sync --frozen --no-dev` (and `uv run --frozen`),
  so Render installs exactly the versions the tests ran with and never picks newer ones at build time.
- **Startup bug found and fixed:** `redis` and `boto3` were never in `[project].dependencies`.
  They only came in through the dev tools `fakeredis` and `moto`, so with `--no-dev` (as in the image)
  the app crashed at startup with `ModuleNotFoundError: redis`. That was true with the old Dockerfile
  too. Both are now regular dependencies. `uv lock` added only those two names; no version changed.
- New `tests/unit/test_production_dependencies.py`: every library `app/` imports must be reachable
  from the main dependencies in `uv.lock`, without the dev group. Against the old lock it fails on
  boto3, botocore and redis.
- **Docker is not installed on this machine, so the image itself was not built.** Instead I checked
  the build step: a clean folder with only `pyproject.toml` and `uv.lock`, then
  `uv sync --frozen --no-dev --no-install-project` on Python 3.12. It installs the locked versions with
  no dev tools, and the app imports and answers `/api/v1/health` with 200.
- **`./scripts/qa.sh` PASSED:** backend 323 unit tests (was 321), **46 database tests passed, 0 skipped**;
  frontend 70 vitest and 24 e2e; gitleaks clean.

**Next action:** review and merge `fix/docker-lockfile` BEFORE creating the Render service (main as it
is would crash on Render). The first Render build is then the real Docker check.

---

## Auth0 tested locally + verified email kept up to date, 8 Dec 2026 (branch `feature/redis-r2`; pushed, not merged)

**Auth0 sign-in, tested by hand** (servers started in Auth0 mode with the values set on the processes
only; `.env` unchanged): sign-in at localhost:5173 worked and every request was accepted. The access token
carried `https://api.aim-app/email`, `/email_verified`, `/name` and `/roles: ["user-aim"]`, with
`aud` including `https://api.aim-app`. The sign-in used an email that wasn't verified yet, so the new user
was saved with no email, and before this fix nothing filled it in later.

**Done**
- **Migration `0010` (additive):** a new function `app_sign_in(sub, email, name)` and an index on
  `lower(email)`. `app_get_or_create_user` is unchanged. On every sign-in, a verified email fills an
  empty or different saved one, unless another AIm user already has it. In that case nothing changes and
  the API logs a warning with the user id only, never the address. An advisory lock per email stops two
  sign-ins at the same moment from both claiming it.
- `get_or_create_user_id` (`app/db/session.py`) now calls `app_sign_in`. The email is passed only when
  the token's `email_verified` is exactly `true` (`core/security.py`, unchanged).
- **Tests:** `tests/integration/test_email_sync.py` (4) covers:
  - unverified then verified fills the email, while `false`, `"true"`, `1` or a missing value never
    change it;
  - a new verified email replaces an old one;
  - an invite sent while the email was missing is refused (403), then accepted after verifying;
  - another user's email is never taken or changed.

  `tests/unit/core/test_security.py` has 4 more cases for "exactly true".
- **Docs:** `DEPLOY_CHECKLIST.md` step 2.3 shows the real Auth0 setup (API `https://api.aim-app`, the
  AIm-only Action with the client-ID check, the roles `admin-aim` / `reviewer-aim` / `user-aim` as
  `https://api.aim-app/roles`). Step 1.7 now says: migrate BEFORE deploying the API (since 0010 every
  request calls `app_sign_in`).
- **`./scripts/qa.sh` PASSED:**
  - backend: 321 unit tests (was 317), and **46 database tests passed, 0 skipped** (was 42);
  - frontend: 70 vitest and 24 e2e;
  - gitleaks: clean.

**Migration applied to dev:** `0010`. I first confirmed that both URLs point at host
`ep-bitter-band-bi4bh3x9`. Downgrading to 0009 and upgrading again both work.

**Waiting for you**
- Your Auth0 test user on the dev branch still has no email. Verify the email in Auth0, then sign in
  once more in Auth0 mode and it fills in. AIm doesn't read the roles yet.

**Next action:** review and merge `feature/redis-r2` (migrations 0009 and 0010). Before deploying, run
`alembic upgrade head` on production.

---

## Redis + R2, 8 Dec 2026 (branch `feature/redis-r2` from `main`; pushed, not merged)

**Done**
- **Redis (optional):** with `REDIS_URL` set, the daily AI limits (per user and overall) and the
  per-minute web-search limits are counted in Redis, so they survive restarts and are shared. Tavily
  and Exa results are cached for 24 h.
  - If Redis is down, the app keeps going in memory, logs one warning and tries Redis again after
    30 s. Users never see an error from it.
  - With no `REDIS_URL` (or `REDIS_ENABLED=false`), nothing changes from before.
- **R2 (optional):** uploaded PDFs are also kept privately at `users/<user id>/documents/<doc id>.pdf`.
  - `GET /api/v1/documents/{id}/file` gives a 5-minute signed link, to the owner only. Strangers and
    teammates who can see a team document get 404.
  - `[p. N]` citations open the PDF at page N: in plan steps, and in chat answers when exactly one
    note is attached. "Your notes" has an Open button.
  - Deleting a document deletes its file, and "Delete my account" deletes the user's whole folder.
  - If R2 fails during an upload, the notes are still saved and the user sees a short note.
  - Older documents still work; they just can't be opened.
- **Docs:** the new settings are in `.env.example` and `docs/DEPLOY.md`.
  `docs/DEPLOY_CHECKLIST.md` has new steps 2a (Upstash, Singapore, the `rediss://` URL) and 2b (R2:
  private bucket `aim-uploads`, a token with Object Read & Write on that bucket only, no public access).
  `scripts/smoke.sh` checks that the new endpoint refuses a request without a token.
- **Tests:**
  - Redis: fakeredis covers both modes, Redis being down and coming back, sharing across processes and
    the cache.
  - R2: moto covers storing, signed links, the per-user delete and the error handling. Dev-database
    tests cover owner-only links, including a teammate, an R2 failure, older documents, deleting a
    document and deleting an account.
  - Frontend: vitest covers the citations, Open, and the upload note.
  - `tests/conftest.py` forces `REDIS_ENABLED` and `R2_ENABLED` to false, so no test can reach the real
    Upstash or R2 values in `.env`.
- **Also fixed:** a re-plan test that failed when run between about 17:00 and 19:00; it was a test bug,
  not a product bug.
- **`./scripts/qa.sh` PASSED** on the branch:
  - backend: 317 unit tests (was 294), and **42 database tests passed, 0 skipped** (was 35);
  - frontend: 70 vitest (was 65) and 24 e2e;
  - gitleaks: clean.

**Migration applied to dev:** `0009` (one new nullable column, `documents.file_key`). Before applying
it, I confirmed that both database URLs point at the Neon *dev* branch host without `-pooler`. I also
ran it down to 0008 and back up (there were no documents on dev). aim-dev and production are untouched.

**Not done / decided for you**
- Teammates can't open a team document's PDF, only its owner can. That's what "nobody can get another
  user's file" means here.
- The Redis client calls are synchronous with a 2 s timeout. When Redis is healthy this costs a few
  milliseconds.
- "Delete my account" removes the files right after the database rows, before the final commit. If that
  commit then fails (rare), the files are already gone.
- **Your `.env` has `REDIS_ENABLED=false`**, so Redis stays off locally until you set it to `true`. R2 is
  filled in, so your local dev API now stores uploaded PDFs in your real bucket.
- `python-dateutil` moved from 4.0.0 to 2.9.0.post0, because boto3's core library needs a version
  below 3. All tests pass.
- Known issue, not fixed: when the re-planner uses "now" as a free slot, a session can start at an
  odd time like 17:01:22. It should be rounded to 5 or 15 minutes.
- DNS: during the run, the Wi-Fi router's DNS refused the Neon dev host, so my commands used a temporary
  `PGHOSTADDR` workaround. Wi-Fi now uses 1.1.1.1. The workaround is removed and the dev servers run normally.

**What you need to set up:** Upstash (checklist 2a) and R2 (2b, already in your `.env` locally). Put
both in Render's settings when you deploy, and run migration 0009 on production with step 1's
`alembic upgrade head`.

**Next action:** review and merge `feature/redis-r2`, then follow checklist 2a and 2b for production.

---

## 0007 + 0008 applied to aim-dev, and the three night branches combined, 8 Dec 2026 (branch `night/2026-12-07-delete-account`, not merged)

- **aim-dev is at 0008.** Backup first: `C:/Users/Bhuman Wadekar/aim-dev-backup-0006.sql` (pg_dump 18,
  764 KB, complete, records version 0006). Both 0006→0007 and 0007→0008 applied without errors; no SQL
  was changed on aim-dev.
- **One branch for one pull request:** `night/2026-12-07` (tasks 10–14 and the morning summary below)
  is merged into `night/2026-12-07-delete-account`, which already held the unshare branch. Git
  reported **no conflicts**. This file was changed on one side only, so both entries are simply
  kept, newest first.
- Two fixes after the merge (`d18f36d`, tests only):
  - **a11y fixture.** `e2e/phone-a11y.spec.ts` gets `shared_by` back on its team goal. It was removed
    on the night branch, where `TeamGoal` had no such field. `e2e/` isn't type-checked, so tsc didn't
    flag it.
  - **act warning.** `src/api/wake.test.ts` waits for the woken request inside `act()`, so React no
    longer warns "update to WakeBanner … not wrapped in act". This came from task 2, not from the merge.
- **`./scripts/qa.sh` PASSED** on the combined branch (twice; the second run after the fixes):
  - backend: 294 unit tests, and **35 database tests passed, 0 skipped**, including the pgvector PDF
    upload, the delete-account tests and the sharer test;
  - frontend: 65 vitest and **24 e2e** (laptop Chromium + iPhone WebKit);
  - gitleaks: clean; the Alembic `path_separator` warning is gone.
- The test-data report still shows 408 rows and 98 `test|` users, unchanged since last night, so no test
  left data behind.
- Applying the migrations earlier this morning took 7 QA runs on the delete-account branch alone,
  because the Wi-Fi router's DNS (192.168.29.1) kept refusing the Neon host. DNS is now on 1.1.1.1,
  and both QA runs on the combined branch passed first time.

**Next action:** review and merge `night/2026-12-07-delete-account` into `main` (one pull request; it
contains all three night branches). Then see the "Needs you" list below: the test-data clean-up, the
Auth0 Action and the deploy.

---

## ☀ Morning summary — overnight run 7→8 Dec 2026 (branch `night/2026-12-07`, not merged)

**Final QA on `night/2026-12-07`:** `./scripts/qa.sh` **PASSED** at 00:43 on 8 Dec.
- Backend: 291 unit tests. **Database tests: 31 passed, 0 skipped** (aim-dev at 0006). The
  leftover check found no new `test|` users.
- Frontend: 62 vitest. e2e: 24 (laptop Chromium + iPhone WebKit). gitleaks: clean.
- It took 3 tries: the first 2 stopped on Neon DNS failures, not on test failures.
- Since last night: backend unit tests 252 → 291, database tests 29 → 31, vitest 41 → 62, e2e 2 → 24.

### Tasks
| # | Task | Status | Where |
| --- | --- | --- | --- |
| 1 | Cost guard (per-user + app-wide daily limits on model calls) | **Done** | `1eae7ca` |
| 2 | Cold starts: "Waking up the server…", retries ~90 s | **Done** | `e8c2e50` |
| 3 | 300-page, 15 MB PDF under 512 MB | **Done**: peak 1,181 MB → 323 MB, same stored vectors | `76a0be9` |
| 4 | Auth0 path against a fake Auth0 | **Done**, 2 bugs fixed | `924f7c5` |
| 5 | `docs/DEPLOY_CHECKLIST.md` + `scripts/smoke.sh` | **Done** | `01aee8a` |
| 6 | Goal detail page (read-only) | **Done** | `8138c79` |
| 7 | Email over HTTPS (resend / postmark / brevo) | **Done** (no account picked) | `c1977fe` |
| 8 | Unshare by the sharer | **Done on its own branch, migration 0007 NOT applied** | `3399cb7`, `ce9a513` on `night/2026-12-07-unshare-by-sharer` |
| 9 | Delete my account | **Done on its own branch, migration 0008 NOT applied** | `a87aaed` on `night/2026-12-07-delete-account` |
| 10 | More e2e: team + share, PDF + `[p. N]`, Progress charts | **Done** (6 runs: 3 flows × 2 browsers) | `da63249` |
| 11 | 375 px + axe in Playwright | **Done**: 8 pages × 2 browsers, 1 serious issue fixed | `f43c602` |
| 12 | Test-data clean-up, dry run | **Done**: nothing deleted | `b8e91a1` |
| 13 | Remove R2, Redis, `VITE_SENTRY_DSN` | **Done** | `bd11e77` |
| 14 | Alembic `path_separator` warning | **Done** | `b425a58` |
| extra | Calendar hid anything before 06:00 | **Fixed** (found by the e2e after midnight) | `fe6f3f9` |

### Branches created (all pushed, nothing merged, `main` untouched)
- `night/2026-12-07`: tasks 1–7 and 10–14. No migration, so it runs on aim-dev as it is (0006).
- `night/2026-12-07-unshare-by-sharer`: task 8 + **migration 0007**, on top of task 7.
- `night/2026-12-07-delete-account`: task 9 + **migration 0008**, on top of the unshare branch
  (0007 → 0008, so merge them in that order).

### Migrations waiting (none applied; aim-dev is still at 0006, its data untouched)
- **0007** replaces `app_unshare_goal`: the owner OR the person who shared the goal may unshare.
  No table, policy or data change.
- **0008** adds `app_delete_my_account()`. It acts only on the signed-in user and has no user id
  argument. Teams you own are deleted like "Delete team", teams you're in are left like "Leave
  team", then only your own rows go. Additive (one new function).
- **Both were run for real on a throwaway Postgres 18** in the scratchpad (not aim-dev; now
  deleted). It had no pgvector, so 0004's two tables were made with a plain array column instead.
  - 0001→0008 upgraded cleanly, and 0008→0007 downgraded cleanly.
  - At 0008: 34 of 35 database tests passed, including the 3 new delete-account tests and the new
    sharer test. The 1 failure is the pgvector upload test, which can't run there.
  - At 0007: the team tests passed (8/8). My commit `ce9a513` says "30 integration
    tests pass"; the true count at 0007 was 31 of 32. Corrected here rather than rewriting pushed history.
- To apply, after reviewing: check out the branch, then
  `cd backend && uv run alembic upgrade head`, then `./scripts/qa.sh`. Undo: `uv run alembic downgrade 0006`.

### Decisions I made for you (change any of them)
- **Cost guard**:
  - counts in memory per API process, so it resets on restart; a persistent counter needs a table,
    which would mean a migration;
  - production refuses a limit of 0;
  - embeddings count once per request; moderation and notes-search question embeddings aren't counted;
  - **set an OpenAI project budget as the hard cap** (`docs/DEPLOY.md`).
- **Auth0**:
  - only a *verified* email is trusted;
  - sessions use refresh tokens in localStorage, so iPhone Safari stays signed in. This needs
    "Refresh Token Rotation" and "Allow Offline Access" switched on in Auth0;
  - `AUTH0_ROLE_NAMESPACE` doubles as the custom-claims namespace.
- **Email**: `EMAIL_PROVIDER=smtp` stays the default. resend / postmark / brevo work once you pick one
  and set `EMAIL_API_KEY`. A failed send keeps the copy-link.
- **Delete account**:
  - sessions you did on a teammate's goal are deleted with you (they are your record);
  - teammates' past sessions on *your* goals go with your goals;
  - your Auth0 login is not deleted (the app has no Auth0 management key), so signing in again
    starts a new, empty account;
  - added a **Sign out** button on the You page (Auth0 mode only); there wasn't one.
- **e2e**: Playwright now uses 2 workers. With more, dev-mode Vite compiled lazy pages too slowly and
  the existing main flow timed out as well. Added the `@axe-core/playwright` dev dependency.
- **Calendar**: the prev/next arrows are text now. FullCalendar's icon font was an unnamed image to
  screen readers (axe, serious).

### Needs you
1. Review and merge in order: `night/2026-12-07` → `…-unshare-by-sharer` → `…-delete-account`.
   Then apply 0007 and 0008 on aim-dev and run `./scripts/qa.sh` (the database tests on those
   branches skip until the database is at their migration).
2. Test data: `cd backend && uv run python scripts/test_data_report.py` (dry run, read-only).
   - On 8 Dec it found 408 rows: 98 `test|` users with their 98 spaces, memberships and preferences,
     14 "Agentic RAG" goals, "Smoke test goal" and "Smoke class".
   - Protected and untouched: your 2 real goals (19 steps, 85 sessions) and your user.
   - Nothing was deleted. The DELETE statements are printed for you to review.
3. Optional: remove the `R2_*`, `REDIS_*` and `VITE_SENTRY_DSN` lines from your `.env`. They're
   ignored now; I didn't touch `.env`.
4. Before the first production sign-in, create the Auth0 post-login Action (`docs/DEPLOY_CHECKLIST.md`
   step 2.3). A user's email is saved at their first sign-in and never updated afterwards; fixing
   that needs a migration.

### Known issues
- Neon DNS lookups fail now and then on this laptop ("getaddrinfo failed"). Retries get through.
  Tonight it stopped 2 full QA runs before the third went through.
- One WebKit e2e run once died with "browser has been closed" before its page opened. It didn't
  repeat in the next 2 full runs (24/24 each).
- The upload memory test stubs the database insert, so only reading, chunking and embedding are
  measured.
- Not done: building the Docker image (Docker isn't installed) and a real Auth0 tenant. The fake
  Auth0, a production-mode API on another port and `scripts/smoke.sh` were checked locally instead
  (19/19 checks; the one CORS FAIL was expected, because that API allowed only https://aim.test).

### Servers
I stopped my servers: the temporary production API (port 8011), vite preview and the throwaway
Postgres. As you asked, I also stopped your dev servers: the API on 8000 and Vite on 5173. Vite's
child process outlived its task, so I stopped it by its PID after checking it was this project's
`vite.js`. Ports 8000, 5173, 5180, 8011, 4173 and 55432 are all free.

Note on 8000: I restarted your dev API once during task 6. `--reload` hadn't noticed a code change
(OneDrive folder), so it served old code.

**Next action:** merge the three branches (in order), apply 0007 and 0008, run the test-data report
and decide on the clean-up, then deploy with `docs/DEPLOY_CHECKLIST.md` and `./scripts/smoke.sh`.

---

## 0006 applied to aim-dev, 7 Dec 2026 (branch `day7/team-management`)

- **aim-dev is at 0006.** Backup taken first: `C:/Users/Bhuman Wadekar/aim-dev-backup-0005.sql`
  (pg_dump 18, complete, all tables, policies and grants).
- First attempt: the migration applied, but 2 of the new database tests failed with
  `ObjectDeletedError`. The cause was the tests: they read `.id` from Goal objects after the
  service had cleared SQLAlchemy's cache, and the row was correctly hidden from that user.
  aim-dev was downgraded to 0005 (confirmed), and no data was lost.
- Fix (tests only, `2937e86`):
  - the tests keep plain ids;
  - acting as each goal's creator, the goal exists in a personal space with the same steps and
    sessions as before, and the other members can't see it;
  - 3 new route tests (delete team, unshare, leave) run against the real functions.
  The routes and the 0006 SQL needed no change: the routes return only the ids passed in and the
  count the function returns.
- Second attempt: `scripts/qa.sh` **PASSED** with 252 backend unit tests, **29 database tests passed,
  0 skipped**, 41 vitest, 2 e2e, gitleaks clean. Still 98 old `test|` users on aim-dev, none new.
- Minor: pytest shows Alembic's DeprecationWarning about `path_separator` missing from `alembic.ini`.

## Task 6: team management, 5 Dec 2026 (branch `day7/team-management` from `day7/ship`; not merged)

### ⚠ You need to run migration 0006 on aim-dev
```bash
cd backend && uv run alembic upgrade head     # 0005 -> 0006, uses DB_MIGRATION_URL
```
I did **not** run it (your rule). Until you do, on this branch:
- qa.sh shows a loud `MIGRATION_PENDING` banner, and all 26 database tests are skipped, **including
  the 4 new ones**. The tests check the database's version first and never run migrations themselves.
- In the app, "Delete team", "Unshare" and "Leave"/"Remove" give an error, because the functions
  they call don't exist yet. Your dev API on port 8000 reloads, so it runs this branch's code
  while this branch is checked out.

**The 0006 SQL has never been executed anywhere.** Docker isn't installed, and my attempt to start
a throwaway Postgres (`uv run --with pgserver`) was blocked by the permission check, so I stopped
there. I reviewed it by hand only. After `upgrade head`, run `./scripts/qa.sh`: the 4 new tests in
`tests/integration/test_team_management.py` are the real check of the SQL. If one fails,
`uv run alembic downgrade 0005` undoes it without losing data.

**Is 0006 additive?** Yes. No table or column is created, changed or dropped, and the upgrade
touches no rows. It adds four SECURITY DEFINER functions and replaces one `spaces` policy with two
stricter ones. The `day7/ship` code still works on a 0006 database (it never writes `spaces`
directly).

### What it does
| Action | Who | What happens |
| --- | --- | --- |
| Delete team (`DELETE /teams/{id}`) | owner only | Every shared goal goes back to its creator's personal space with its steps and sessions; future planned sessions someone else was doing go back to the creator (done and past ones keep who did them); team events and notes go to their owners' personal spaces; then invites, memberships and the team go. **Nothing personal is deleted.** |
| Unshare goal (`DELETE /teams/{id}/goals/{goal}`) | team owner only | The goal, its steps and its sessions are kept; the goal moves back to its creator (steps unassigned, future sessions back to the creator). |
| Leave (`DELETE /teams/{id}/members/{me}`) | anyone but the owner | Goals you shared come back with you; your steps on other goals are unassigned and their future sessions go to each goal's creator; your team events and notes go to your personal space. The owner can't leave; they delete the team. |
| Remove a member | owner; a lead (members and viewers only) | Same as leaving, done by someone else. Now in the same database function. |

- The UI: "Unshare" on each shared goal and a "Delete team…" section (owner only, each with a
  second tap to confirm). After deleting or leaving, you land back on the team list.
- **Security fix in 0006:** before, any member (even a viewer) could, through the database, delete
  the team row (which deletes every shared goal and its steps and sessions) or make themselves
  owner. No route did that, but the app role was allowed to. Now members can only read `spaces`,
  and only the owner can rename.
- **Decisions I made (say if you want them different):**
  - Only the **team owner** can unshare, not the goal's creator. That's what you asked for. A
    creator who wants their goal back can leave the team.
  - Leaving takes your shared goals with you, so nobody keeps working on your goal after you leave.

### Tests
- Unit (fake DB, `test_team_service.py`): only the owner reaches the database for delete/unshare;
  a lead, member or viewer gets 403 first; another team's goal gives 404; database refusals map
  to 403/404.
- Database (`test_team_management.py`, run after the migration):
  - a lead, member, viewer and outsider can't delete or unshare: through the service, raw SQL on
    `spaces`, and the internal function;
  - deleting a team keeps every goal, step and session of every member (counted before and after);
  - unsharing keeps the goal, steps and sessions;
  - leaving takes your goals back and hands back your steps.
- Frontend (`TeamPage.test.tsx`): the owner unshares and deletes after confirming; a lead, member or
  viewer sees neither button; leaving goes back to the team list.

| Check (`day7/team-management`) | Result |
| --- | --- |
| `scripts/qa.sh` | **PASSED** |
| Backend unit tests | 252 passed, 1 live deselected |
| Backend database tests | **26 skipped: MIGRATION_PENDING** (aim-dev is at 0005) |
| Frontend vitest | 41 passed |
| Playwright e2e | 2 passed |
| gitleaks | no leaks |

On `day7/ship` (no 0006) the database tests run: 22 passed, 0 skipped.

---

## Day 7 prep run 5 Dec 2026 (branch `day7/ship` from `day6/teams`; not merged)

### Done
1. **Database tests in qa.sh.** The 19 database tests (now 22) run whenever `DB_URL` is set, using
   `DB_MIGRATION_URL` (owner role; each test switches to `pilot_app` like the app). Or set
   `TEST_DB_OWNER_URL`, e.g. to a throwaway Postgres. qa.sh prints "Database tests ran: N passed",
   or a big SKIPPED banner with the count; `QA_REQUIRE_DB=1` turns a skip into a failure, and
   `AIM_SKIP_DB_TESTS=1` opts out.
   - **Fixed:** `test_row_level_security.py` used to COMMIT its test users and goals on every run.
     It is now one rolled-back transaction.
   - A session guard (`tests/integration/conftest.py`) fails the run if any test user, or their
     goals, events, plan changes or invitations, is left behind.
   - **Not done:** the throwaway-Postgres option, because Docker isn't installed on this machine.
     `TEST_DB_OWNER_URL` already accepts any database, so a Docker option only needs a `docker run`
     wrapper.
2. **Bundle size.** The Calendar, Progress and Team pages are lazy-loaded (`React.lazy`, inside each
   page's ErrorBoundary). First-load JS dropped from **967.88 kB (281.22 kB gzip) to 269.18 kB
   (85.19 kB gzip)**. Recharts (389 kB, chunk `format-*.js`) loads only with Progress or Team, and
   FullCalendar (275 kB) only with Calendar. The ">500 kB" build warning is gone. Named vendor chunks
   were tried and dropped, because Rollup pulled React into them and preloaded them on every page.
3. **Production readiness** (`docs/DEPLOY.md`: settings, migrations, start, checks, rollback):
   - With `APP_ENV=production` the API **refuses to start** with unsafe settings: local sign-in,
     missing Auth0 settings, a non-https or localhost `FRONTEND_URL`, `DB_URL` on localhost or using
     the owner role, no OpenAI key, `DEBUG` logs or demo data. The error lists names only, never values.
   - New `GET /api/v1/health/ready` (database `SELECT 1`; returns 503 when the database is down).
     `GET /api/v1/health` stays liveness-only.
   - CORS: `FRONTEND_URL` only, no credentials, only the methods and headers the app uses.
     The API sets no cookies.
   - `/docs` is off in production. Every answer carries security headers (nosniff, DENY,
     no-referrer, no-store, CSP, plus HSTS in production); the middleware leaves streamed chat
     answers untouched (tested).
   - A test checks that `.env.example` lists every setting and holds no secrets.
   - Pooled DB connections are recycled every 4 minutes. Neon had dropped idle ones, which showed up
     as two 500s in your dev server log while you used Cancel invite.
4. **Security pass, Day 4–6 routes.** Every team, goal and upload route was checked for an
   ownership or role check. Two gaps were found and fixed, each with a database test in
   `test_teams.py`:
   - **Team-space events:** a member could delete a teammate's event. An attempt to change it failed
     inside the database as a raw 500. Now only the person who added the event can change or delete it.
   - **Shared goals:** a member could archive a teammate's shared goal for everyone. Now only the
     creator, or the team's owner or a lead, can (a viewer never can).
   - Checked, no gap:
     - teams: invite, cancel, roles and remove (owner/lead rules; leads can't touch leads); share
       (creator only); assign (members only take free steps; viewers can't); free slots (members only);
     - documents: delete (owner only); upload with a goal (needs write access to that goal's space);
     - sessions: move and mark (own sessions only);
     - plan changes: only the person who requested them;
     - Insights: an allow-list plus RLS;
     - chat: creates new goals only; attached notes are filtered by RLS.
5. **Also fixed:** the WebKit e2e flaked twice. The e2e now waits for the lazy calendar grid. The
   chat scrolled smoothly even for "reduce motion" users; it now jumps, and that also stopped the
   flake (8/8 repeated runs pass).

### Test results (end of run, `day7/ship`)
| Check | Result |
| --- | --- |
| `scripts/qa.sh` | **PASSED** |
| Backend unit tests | 242 passed, 1 live deselected |
| Backend database tests (aim-dev) | **22 passed, 0 skipped**, no test data left behind |
| Frontend vitest | 39 passed |
| Playwright e2e | 2 passed (Chromium 1280 px + WebKit iPhone) |
| gitleaks | no leaks |

### Waiting for you
1. **Old test data on aim-dev:** 98 users with `auth_sub` starting with `test|` and 14 goals made
   by them. Earlier runs of the RLS test left these, before today's fix. I didn't delete them (your
   rule). New runs leave nothing (the guard enforces it).
2. **Decisions about team spaces (working as built):**
   - Team members see **team-space** events with their titles, and team-space notes (PDFs attached
     to a shared goal). Personal events and notes are never shared.
   - Team members can read the step titles and session times of a shared goal.
   Say if any of that should be narrower.
3. Your dev servers (ports 8000 and 5173) are still running, as you asked. The API reloads on
   file changes, so it now runs the code of whichever branch is checked out. It hadn't picked up
   `/health/ready` when I tried it, so restart it to be sure.
4. Docker for the throwaway-Postgres QA option, and the deploy items listed in `docs/DEPLOY.md` § 5.

---

## Daytime run 4 Dec 2026 (branches `day4/rag` → `day5/dashboard` → `day6/teams`, stacked, not merged)

### Summary for when you're back
**Done (all 6 items):** WebKit check + fixes, the three known issues, Day 4 RAG, Day 5 Progress and
insights, Day 6 Teams-lite (**feature freeze**), and a Playwright e2e of the main flow.
Branches are stacked and pushed, nothing merged: `night/2026-12-03` → `day4/rag` → `day5/dashboard` →
`day6/teams`. Review/merge in that order (each one contains the ones before it).

| Check (end of run, branch `day6/teams`) | Result |
| --- | --- |
| `scripts/qa.sh` | **PASSED**: ruff, format, mypy, compile, pytest, eslint, vitest, build, e2e, gitleaks |
| Backend pytest | 221 passed, 19 skipped (DB tests without `TEST_DB_OWNER_URL`; **all 19 pass on aim-dev**), 1 live deselected |
| Frontend vitest | 39 passed |
| Playwright e2e | 2 passed (laptop Chromium 1280 px + iPhone 13 WebKit) |
| gitleaks | no leaks |

**Not done:** nothing from the list. Day 7 items besides e2e (SLO config, Langfuse gold sets, a
second-user e2e, README/demo video, hosting) are untouched.

**Waiting for you**
1. `.env`: the `DB_URL` line still starts with a duplicated `DB_URL=`. I didn't change it; servers and
   tests ran with a process-only fix. Please delete the extra `DB_URL=`.
2. Team invites send real email through your SMTP settings. I never sent one: in the browser check
   SMTP pointed at a closed local port, so the app showed its "copy this link" fallback. Try one real
   invite to yourself to confirm your SMTP account works. `FRONTEND_URL` sets the link in the email.
3. aim-dev now has migrations up to `0005`, plus test data from the browser checks (a team "QA crew"
   holding your Couch-to-5K goal; the test PDF was deleted).
4. Review and merge the four branches (I never merge).

**How to try each feature** (API: `cd backend && uv run uvicorn app.main:app --reload`; web: `cd frontend && npm run dev`)
- *Chat history:* plan something in Chat, refresh the page, and the conversation and the open question or plan are still there.
- *Repeating events:* Calendar → Add event → Repeats "Every weekday"; drag one → "Only this one" / "All of them".
- *Your notes (RAG):* Chat → Notes → Upload a PDF → "Explain <topic> from my notes" → the answer cites `[p. N]`.
- *Progress:* Progress tab → cards, work left vs ideal, planned vs done, steps; "Show as table"; Ask
  "How much did I do last week?".
- *Teams:* Teams (side nav, or the "Teams" button on Goals on a phone) → Create team → Invite
  (email or copy link) → open `/join/<token>` signed in as the invited email → Share a goal → pick
  who does each step → "When is everyone free?" → Workload chart.
- *e2e:* `cd frontend && npm run e2e`.

**Known issues (new, minor)**
- `vite build` warns that the JS bundle is ~970 kB (FullCalendar + Recharts). Splitting routes with
  `React.lazy` would fix it; not done (feature freeze).
- In vitest, Recharts logs "width(0) and height(0)" because jsdom has no layout. It's a warning, not
  a failure; the charts render in real browsers (checked).

### 1. WebKit (Playwright iPhone 13) check — done (branch `day4/rag`)
Checked sign-in (Auth0 mode on a second Vite), consent, Chat, Calendar, Goals and Settings in WebKit
iPhone 13 and Chromium 1280 px: no console errors, no horizontal scroll. Found and fixed:
- **Re-plan moved 60 sessions** for one 30-min "Busy now" on a packed morning (rule 3b cascade walked
  the whole plan). Now at most 3 later sessions shift (`MAX_CASCADE`); otherwise the work goes to the
  earliest free time and the change is flagged `order_relaxed`, shown on the card (rule 3c). The done
  piece and its rest count as one session for the daily cap. Same click now: 2 sessions, same day.
- iPhone Safari zoomed on fields under 16 px: every input/select/textarea is now ≥ 16 px.
- "Busy now" chips fit one row on a phone; Settings, Goals and the sign-in screen use the design tokens
  and 44 px touch targets; Settings gained "Sessions per day"; Goals shows domain, plan shape and status.

### 2. Known issues — done (branch `day4/rag`)
- **Chat history after a refresh:** `GET /api/v1/chat/{thread_id}` returns the messages and whatever AIm
  waits for (questions or the plan preview, rebuilt against today's calendar); the Chat page loads it
  on mount. Checked in WebKit with a real model run: identical before and after reload.
- **No DB transaction while the model runs:** `chat_service` now checks consent in a short transaction,
  runs the graph on the checkpointer's autocommit connection, and opens a short transaction only for
  the plan preview. A unit test fails if any model call happens inside a transaction.
- **Repeating events:** "Repeats" (never / daily / weekdays / weekly) in Add event; drag an occurrence →
  "Only this one" / "All of them"; tap → "Delete this one" / "Delete all". Migration `0003`
  (`events.skipped_starts`, applied to aim-dev). A new or moved series now re-plans every clashing
  occurrence up to a year ahead (it used to re-plan nothing). Integration tests on aim-dev.

### 3. Day 4 — RAG ("your notes") — done (branch `day4/rag`)
- **Upload:** Chat → **Notes** → Upload a PDF (text PDFs, ≤ 15 MB, ≤ 300 pages, ≤ 50 per user).
  pypdf → page-tagged chunks (~1000 chars, 150 overlap, never across pages) → text-embedding-3-small
  (1536) → `chunks` with pgvector HNSW + generated `tsvector` (migration `0004`, RLS on `documents`
  and `chunks`, applied to aim-dev). Embedding runs outside any DB transaction.
- **Retrieval:** `rag/retriever.py`: keyword 24 + vector 24 → RRF `1/(60+rank)` → top 6.
- **"Explain X from my notes":** new router intent `notes_question` → `notes_agent`. The model cites
  passage numbers; the code swaps them for the stored page (`[p. 2]`), so pages are never invented.
  Nothing found → says so without a model call.
- **Curriculum cites `[p. N]`:** with notes attached, research adds the passages as sources first; a
  step based on one shows "Your notes · title, p. N" on the plan card. The Critic accepts it as a source.
- **Settings → Your notes:** list + delete (two taps). Chips in the composer attach up to 5 PDFs.
- **Tests:** unit (pdf reader, chunker property test, RRF, retriever, notes agent, citations, graph +
  chat service with fake notes), integration on aim-dev (upload → search cites page 2, another user
  sees nothing, delete removes chunks; bad files refused before any embedding), 5 new frontend tests.
- **Checked in the browser** (real model + embeddings): 390 px upload → "Explain how enzymes work from
  my notes" → answer with `[p. 2]`; Settings at 1280 px; no console errors, no horizontal scroll.
- QA: backend 131 passed (11 DB tests skipped without a DB; all 11 integration tests pass on aim-dev),
  frontend 26 passed, build OK, gitleaks clean.

### 4. Day 5 — Progress and insights — done (branch `day5/dashboard`)
- **Progress tab:** per goal: cards (% done, time done / left, next session, pace shown as icon + word),
  **work left vs ideal** (burndown), **planned vs done per week**, **step progress**, plus an all-goals
  weekly chart. Each chart in its own `ErrorBoundary` with "Show as table". `GET /api/v1/progress`;
  every number from SQL + `skills/progress.py` (property tests).
- **Insights agent** (`agents/insights_agent.py`): chat intent `progress_question` and the Progress
  screen's Ask box (`POST /api/v1/progress/ask`, Safety Gate first). The model picks one of 6
  allow-listed queries + a period label; `guardrails/sql_guard.py` checks every query at import and
  runs it with typed bound parameters, `statement_timeout` and a row limit as `pilot_app` under RLS.
  Code writes the facts; the answer must only use numbers from them (else the plain facts are shown).
- **Input guardrails** (`guardrails/input_guard.py`): every chat message / answer / change request is
  normalised (NFKC, invisible and control characters, length); insights questions with SQL, other
  people's data or "ignore your instructions" are refused before any model call or query.
- **Checked in the browser** with real data and the real model at 390 and 1280 px: no console errors,
  no horizontal scroll; "What is coming up in the next 7 days?" answered from the database; a SQL /
  "everyone" question refused. Fixed while checking: uneven hour ticks, a broken "Not started" icon.
- **Tests:** progress + periods skills (with hypothesis), sql_guard (dangerous SQL can't register;
  typed params; timeout + bound params + row limit), input_guard, insights agent through the graph,
  insights + progress services, integration on aim-dev (all 6 queries run; Alice never sees Bob's
  minutes; a bad time zone never reaches the DB), 7 new frontend tests.

### 5. Day 6 — Teams-lite — done (branch `day6/teams`) · feature freeze
- **Migration `0005`** (applied to aim-dev): `invitations` (only the sha256 of the token; 7 days; once;
  only the invited email), SECURITY DEFINER `app_create_team`, `app_accept_invite`, `app_team_members`,
  `app_team_busy` (start / end / repeat rule only, max 62 days). **Fixed a hole from 0001:** any member
  could add people or change roles; memberships now need owner/lead to add/change/remove, nobody can
  touch an owner row, anyone but the owner may leave.
- **Fixed a privacy bug** found on the way: the calendar listed every session RLS let you read, so a
  teammate's sessions on a shared goal showed up in yours. Sessions are now filtered by user.
- **Backend:** `team_service` (create, invite by SMTP with a copy-link fallback, join, roles, leave,
  share a goal, assign steps — future sessions move to the assignee and overlaps with their busy time
  are counted — common free slots, workload), `integrations/mailer.py`, `/api/v1/teams/*` routes.
- **Frontend:** Teams (side nav on laptops; a "Teams" button on the Goals page on phones), team page
  with Shared goals, Workload chart (Assigned teal / Done accent, table view, ErrorBoundary), "When
  is everyone free?" (30 min / 1 h / 2 h), Members (roles, invite, waiting invites, leave), and
  `/join/<token>` that joins only on an explicit tap.
- **RLS proofs** (`tests/integration/test_teams.py`, aim-dev): a teammate never sees another member's
  personal event (direct SQL, calendar, busy function columns, free slots skip it, an outsider gets
  nothing); a member can't add people or promote themselves; viewers read only; invite flow.
- **Checked in the browser** at 1280 and 390 px with SMTP pointed at a closed local port (no email
  was sent): create team, invite (the copy link appears), share a goal, assign a step, free slots;
  no console errors, no horizontal scroll. This left a team "QA crew" with your Couch-to-5K goal in
  it on aim-dev (dev data).

### 6. Playwright e2e — done (branch `day6/teams`)
`frontend/e2e/main-flow.spec.ts`: chat → question → plan preview (the AI-generated line sits above "Add
to my calendar") → booked → the session shows in the real FullCalendar → "Busy now 30m" clashes →
re-plan card → "Move them" (the session moves to tomorrow's column) → Undo (back again). Runs in
Chromium 1280 px and WebKit iPhone 13, checks for no console errors and no sideways scroll. An
in-memory fake API (`e2e/fakeApi.ts`, page.route) means no backend, DB or model, so it is
deterministic and free, and it runs in `scripts/qa.sh`.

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
- **Day 3 (live calendar, complete):** FullCalendar week grid (3 days on phones) with free time
  shaded, "Busy now" 15m/30m/45m/1h, tap empty time to add, drag/resize events and sessions (a dragged
  session is pinned); `skills/replanner.py` (moves or shortens only clashing sessions, keeps order,
  deadline, done minutes and the daily cap; later steps cascade only when order leaves no room; property
  tests on 300 random calendars); `replan_service` + `plan_changes` (proposed → approve / reject, undo;
  `approval_mode` auto applies at once; stale proposals refused with 409); sessions marked done /
  partly done (minutes) / missed → the missing minutes get a re-plan proposal. Re-plan card with
  "Move them" / "Choose times" / Undo. Checked in the browser on aim-dev at 1280 px and 390 px.
- **Safety red-team (live, 104 cases, one run):** refuse recall 100%, support recall 100%, false refusals
  2.4% (SLO ≤ 5%). Report: `evaluation/reports/safety_redteam_latest.json`.

### Test results (end of run)
| Check | Result |
| --- | --- |
| `scripts/qa.sh` | **PASSED** (ruff, format, mypy, compile, pytest, eslint, vitest, build, gitleaks) |
| Backend pytest | 98 passed, 7 skipped (integration tests: need `TEST_DB_OWNER_URL`; all 7 pass against aim-dev when set), 1 live deselected |
| Frontend vitest | 11 passed |
| gitleaks | no leaks |

### Not done
- **Day 4 (RAG)** not started.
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
- Calendar API times all carry a time zone but mix UTC (sessions) and local offsets (events); harmless
  (the UI converts both), could be unified later.
- Moving ALL occurrences of a repeating event to another weekday is refused (change the time only,
  or delete and re-add); one occurrence can move anywhere.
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
4. On the Calendar, press **Busy now 1h** (or add an event over a session): the re-plan card shows
   what moves; press **Move them**, then **Undo**. Tap a session → **Missed** to see it re-booked.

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

The production database is at **0015** (10 Dec; the 0010 backup is at
`C:\Users\Bhuman Wadekar\aim-prod-backup-0010.sql`). Set the Render env vars listed in "Production
migrated to 0015" at the top, review and merge `night/2026-12-09`, deploy, run `./scripts/smoke.sh`,
then work through "Still failing after the day run" in `docs/EVAL_RESULTS_2026-12-09.md`.
Still open from before: production steps in `docs/DEPLOY_CHECKLIST.md` 2a (Upstash) and 2b (R2), the
`backend/scripts/test_data_report.py` dry run and clean-up decision, Langfuse gold sets, the README and
the demo video.
