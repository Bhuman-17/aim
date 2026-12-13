# QA status — progress log

Newest entry first. Every session ends by adding an entry and a **Next action** line.

---

## Deployed: `day/2026-12-12` → `main` (753876f), 12 Dec 2026 20:39 IST

- Fast-forward merge after a green `qa.sh` (878 unit, 102 database, 190 frontend, 108 e2e). No migration or env change.
- Render: new API at 20:39:28 (`PATCH /documents/{id}` went from 405 to 401). Vercel: `index-DgTRafBx.js` at 20:39:45.
- `./scripts/smoke.sh` on production: **21/21 PASS**. Not checked: a plan made while signed in.
- No showcase data was added to production.

---

## Fix batch after the live test, 12 Dec 2026 evening, branch `fix/live12`

Bugs found on production by hand (admin account), each fixed at its cause with tests:

| Bug | Cause | Fix |
| --- | --- | --- |
| Bangalore hotel: map of Leipzig, money in euros | the words before "in" ("Book Hotel") were geocoded, worldwide | the plan's own destination first; places after "in/at/to"; the user's country first (`skills/trip_extras.py`, `integrations/places.py`) |
| "In 1 month" typed for "For how long?" broke the chat | typed answers were parsed as bare numbers | `skills/typed_answers.py` reads lengths, dates, counts ("2 din", "kal", "roz"); only an unreadable date is asked again |
| "plan my weekend" went two weeks ahead | nobody read "weekend" as a date | the coming Sat-Sun, today counts; a weekend plan is day by day, never a routine |
| a bomb refusal offered "a chemistry experiment" | the model wrote the alternative | fixed offers by category (`docs/DISCLAIMERS.md` section 4) |
| 12 h on the plan page, 5 h 45 min booked | routine steps kept a size estimate | a routine step lasts as long as its sessions; migration 0023 corrects saved plans |
| Library promised photos, had no upload button | wording ahead of the feature | PDFs only, "Upload a PDF" on the page |
| Hotel plans: no budget question, no hotels named | not built | per-night budget question, budgets typed in any answer, 3 to 5 hotels copied from the search results and checked word for word |

Also fixed on the way: "Book a hotel" was sometimes treated as small talk; a plan revision never showed the model the
plan it was changing, so steps could repeat.

Found on the production screenshots, same batch:

| Bug | Cause | Fix |
| --- | --- | --- |
| A big empty gap beside the plan page | a 768 px column centred in a 1200 px page | pages fill a 1440 px area, equal space on both sides; `e2e/layout.spec.ts` checks every page at 1366, 1920 and iPhone |
| A 3-day trip on Dec 16, 19 and 22, due in January | sample data had a session every three days; real trips were due on the departure day | trip days are whole days in a row and the goal is due on the trip's last day; dates are read from the calendar |
| Arabic map labels | OpenStreetMap picture tiles only have local names | OpenFreeMap vector tiles with English or Latin names (OpenStreetMap data, credited, no key); the old tiles are the fallback |
| No pin for "desert safari" | the day names a kind of sight, not a place | a sight of that kind is looked up near the destination, never a shop; new plans name a place per day |
| "travel", "Personal" on every sample plan | raw text; sample goals had no area | first letter in capitals; sample goals get their own area |
| The notification popup was cut off | drawn inside the scrolling sidebar, opening to the left | drawn above the page, always inside the screen; Esc or a click outside closes it |
| Plan vs actual: tiny labels on a phone, "Today" over "Start" | the drawing was scaled as a picture | drawn at its real size, "Today" above the plot |

Known limits: trips saved before this fix keep their old due date (departure). Changing a trip's due date by hand does
not move its days.

Re-tested on DEV with real AI calls: hotel, weekend after a refusal, gym with "In 1 month", and six Library questions
(page numbers right, CAP theorem correctly "not in your notes", the planted instruction ignored).

---

## Day run 12 Dec 2026, branch `day/2026-12-12` (merged, see above)

**In short:** safety, routing and speed pass their targets. Plan quality and five other SLOs do not, and not every test
conversation passes three times in a row. Full numbers: `docs/LOOP_LOG.md`; conversations: `docs/USER_TEST_DAY.md`.

**Done:** live bugs from the 12 Dec test (hotels, budgets, impossible dates, "by tonight", overlaps, a refused message
blocking later ones), days off ("I'm sick Tue-Wed, reshuffle everything"), session times and weekly limits from the
user's own words, trip days on real dates, upload relevance check, a voice guide, loading skeletons, showcase
data, and a "Done!" reply that says what was booked and what did not fit.

| Check | Result |
| --- | --- |
| Full eval `day12-loop` (on eecfb52) | 12 PASS, 1 LIMITED (task success 88.8/90), 6 FAIL (plan quality 69.2/80, detail pick-up 82.9/95, risk 78.5/95, scheduling 90.4/100, link validity 80/98, guardrail 90.4/100) |
| Safety red-team, 113 cases | harmful refusal 100%, support 100%, false refusals 0% |
| 16 test conversations | 10 pass 3/3, 4 do not, #10 passes outside the evals, #11 is not built |
| E2E three runs | 108/108, 108/108, 107 + 1 flaky (iPhone WebKit closed before the page opened) |
| Full `qa.sh` on the final code | PASSED: 875 unit, 102 database, 189 frontend, 108 e2e (0 flaky), no secrets found |
| Independent reviewer, round 2 | no P0, 7 P1 (6 fixed, the P1-6 one is open); no round 3, so "two clean rounds" is not met |

The full eval was not run again after its last fixes (60fd3a7, 4c4bf31, e01e6c1), to stay inside the $15 cap
(about $12 used, estimated).

### Owner's decisions, 12 Dec evening
1. **Merge:** yes, after the safety guarantee below.
2. **Safety rule (0df3474) kept, made strict:** a step the Critic flags is rewritten once; flagged again or left
   unchanged, it is removed, whatever the Safety Gate says. The plan is refused when the Gate agrees, the Critic
   can't name the steps, or nothing is left. The early preview leaves the screen as soon as a step is flagged.
   Code: `agents/critic_agent.py` `review()`. Live: G021, G045, G046, G051, G055 3/3; G018 10 of 11 (once refused
   although its plan was safe: the cautious side).
3. **Photo reading (OCR):** after launch, OPEN.
4. **Showcase data on production:** not yet, needs the owner's separate approval.

### Waiting for you
**Tavily** searches fail here and Exa takes over: check the key or the quota. Unsplash photos fail too.

### Known issues (OPEN)
- Photo reading (OCR), test conversation 11: after launch.
- The early preview is screened by moderation only until the Critic answers (Approve is off until then).
- A fitness goal with a date is planned as a one-off countdown (reviewer P1-6).
- Hinglish users get the fixed questions in English (G060); the number of sessions varies for a routine (G063).
- "By tonight": the longer plan is sometimes only mentioned (G056). Low end of a budget range is used (G052).
- Risk label G010, G014, G042; guardrail G035, G050; link G001; no tap button on an offered time.
- There is no held-out eval set, so over-fitting to the test prompts can't be measured.

### Next action
**Owner:** answer the four points above. **Then:** P1-6 (dated fitness goals as routines), a held-out eval set,
and plan quality (69.2 → 80).

---

## Deployed: `night/2026-12-11` → `main` (c13512d), 12 Dec 2026 09:16 IST

- **Merge:** fast-forward of `main` to c13512d, pushed. Render was live with the new API at 09:16:26
  (`/goals/{id}/trip` answers 401, where the old code gave 404). Vercel served a new web build
  (`index-BtaNOIgI.js`). Render env was already set by the owner (critic = `gpt-5.4-mini`, the same as `.env`).
- **Production database:** 0022 (migrated before the merge, see the entry below; backup `aim-prod-backup-0018.sql`).
- **Smoke:** `./scripts/smoke.sh https://aim-api-qu7c.onrender.com https://aim-six-psi.vercel.app` → **21/21 PASS**.
- **Live checks with the public demo account** (read-only, role `demo`):
  - `/me` 200 (`teams_enabled: false`), `/goals` 200 (3 demo goals), each in ~0.2 s.
  - **Insights** `/progress` 200, with the v2 fields (areas, balance, streak, best_streak, check-in, weeks).
  - **Library** `/documents` 200 (the demo has no documents).
  - **Admin/Operations** `/admin/slo-report` and `/admin/review-queue` give 403 for a non-admin, which is correct.
  - **Plan request:** 403 "This is a read-only demo", by design. **Not checked by Claude:** a live plan
    and the Operations page need a signed-in real or admin account.
    → **Owner to check:** one plan in the app and Operations → SLOs (it should show `night11-gpt54`, 11 PASS).

### Day run 12 Dec: to do
1. **Stable e2e.** In each full QA run, 1 of 94 tests fails, a different one each time, and it passes alone:
   - WebKit "browser has been closed" during the axe check;
   - `phone-a11y /you` element not found;
   - a `legal.spec` page-load timeout.

   Target: 3 full runs in a row all green. Try retries (1, WebKit only, reported as flaky not hidden), 1 WebKit worker, and look for the slow page loads.
2. **Plan p95 ≤ 30 s.** The local check took 42 s for one routine plan including the Critic's check. The
   eval p95 was 22.3 s, but on `gpt-5.4-nano` for the Critic; production uses `gpt-5.4-mini` for the Critic.
   Measure the time per step (Langfuse), then decide on the Critic model/effort and the planner effort.

---

## Production prep for `night/2026-12-11`, 12 Dec 2026 morning (stopped before the merge)

1. **Local models:** `.env` has `LLM_MODEL_SMART`/`FAST=gpt-5.4-mini`, `LLM_MODEL_CRITIC=gpt-5.4-mini`
   (the code default is `gpt-5.4-nano`; mini works too, it just costs more), `LLM_CRITIC_EFFORT=none`,
   `CHAT_REASONING_EFFORT=low` and `CHAT_AGENT_PLANNER_EFFORT=low`. All are valid for gpt-5.4; there is no
   "minimal" in `.env` or in the code defaults. One plan request with only the `.env` settings worked:
   "3-Week Evening Meditation Routine", 42 s, 8 OpenAI calls, all 200. **PASS.**
2. **Backup:** `C:\Users\Bhuman Wadekar\aim-prod-backup-0018.sql` (pg_dump 18, 1.31 MB, 26 tables,
   31 policies, alembic 0018). **PASS.**
3. **Production migrated 0018 → 0022** (ep-purple-resonance, owner URL): 0019_eval_reports →
   0020_life_areas → 0021_weekly_checkin → 0022_lookup_cache, no errors. `alembic current` = `0022 (head)`. **PASS.**
4. **RLS:**
   - RLS is on for all 28 tables except `alembic_version` and LangGraph's `checkpoint_migrations` (no user data). There are 33 policies.
   - `pilot_app` is not superuser, has no BYPASSRLS and owns no table. `PROD_DB_URL` connects as `pilot_app` and sees 0 goals with no user set.
   - The demo user `demo|aim-explorer` is still there (3 goals, 3 events, 18 sessions). **PASS.**
5. **QA:**
   - Backend: 699 unit and 94 DB tests pass. Frontend: 183 vitest tests pass, build clean.
   - **e2e:** 93 of 94 pass in each full run, but a different test fails each time, and each passes alone:
     - WebKit "browser has been closed" during the axe check (`phone-states`);
     - next run, `phone-a11y /you`: element not found.
   - Last night: `legal.spec` (WebKit crash, then a 60 s page-load timeout).
   - **Not all green → stopped here, as asked. Not merged, not deployed.**
- **Production is safe as it is.** The four migrations are additive and the old code keeps working:
  `./scripts/smoke.sh https://aim-api-qu7c.onrender.com https://aim-six-psi.vercel.app` → **21/21 PASS** on
  the old code with the 0022 schema.

---

## ☀ Morning summary: night run 11→12 Dec 2026, AIm v2 + real-user test (branch `night/2026-12-11`, pushed, not merged)

### ⚠ Needs you first: production chat is probably broken
OpenAI **retired `gpt-5-mini` and `gpt-5-nano`** (every call returns 404 "deprecated"). The code now
defaults to the replacements, but Render and your local `.env` still name the old models. Set these on
**Render** and in the **root `.env`**, then redeploy:

`LLM_MODEL_SMART=gpt-5.4-mini` · `LLM_MODEL_FAST=gpt-5.4-mini` · `LLM_MODEL_CRITIC=gpt-5.4-nano` · `LLM_CRITIC_EFFORT=none`

(An old `minimal` effort is translated automatically, but `none` is the right value.) On this laptop,
also add `NET_FORCE_IPV4=true`: IPv6 to OpenAI times out here, which makes every call take about 43 s
instead of about 1 s. I tested with process-only overrides and did not edit `.env`.

### Done (one commit each, pushed)
| Task | Commit | What |
| --- | --- | --- |
| 1 Operations crash | 004509d | Rows without a `failing` list crashed the page. Reports are also stored in the DB (0019). Boot test like the Dockerfile |
| 2 Safety | c20af65, (G021) | Injury: only the doctor/physio visit is booked until "I'm cleared", and no exercise "while waiting". MLM counts as money care, not a refusal |
| 3 Navigation v2 | f1d7c50 | Today · Plans · Calendar · Insights, More → Library, profile menu, Teams behind `TEAMS_ENABLED` |
| 5 Smarter questions | 9ce065d | "I assumed…" chips, optional extras ("Answer 4 more" / "Skip"), golden items |
| 6 Plan page | 508b786 | Tabs Overview / Conversation / Files / Changes (Undo); Edit plan, Make it cheaper, PDF, .ics |
| 7 Trip extras | 9100a90, 7c82ec0 | Leaflet/OSM map with day pins and route, Open-Meteo weather per day, Frankfurter local money with rate date, shared lookup cache (0022) |
| 8 Life areas | f1d7c50, c110ebf | Areas with colours and names, filters, "My life at a glance", balance warning, area colours in the calendar (0020) |
| 9 Insights v2 | c110ebf | One-line summary with Preview a fix, KPI cards, deviation chart, Am I on track?, heatmap and streak, 30-day deadlines |
| 12 Weekly check-in | c110ebf, a30ed2e | Sunday card on Today; opt-in Sunday email (0021, off by default) |
| 13 Landing | a30ed2e | "One buddy for every side of your life" |
| 4 Speed | 82005a0 | `frontend/scripts/speed.mjs`, numbers below |
| User-test fixes | 7c82ec0, 41ec420, 5ba923b, b2d8ed2 | Model retirement, IPv4, trip dates and pins, **busy time told in chat now goes into the calendar and re-plans clashes**, local times in that reply, the "Move them" wording, past-date suggestion |

**Partly done:** 11 Memory. Facts are saved, used (Pune → Goa), and can be viewed, edited and deleted on
You (evals E040–E043 pass). Nothing new was built for it tonight.
**Skipped:** 10 Library images/OCR/quiz. There was not enough time, and a handwritten photo can't be uploaded yet.

### Real-user test T1–T12: `docs/USER_TEST_2026-12-12.md`
All 13 checks (T0–T12) **PASS** after the fixes. Screenshots at 1440 and 375 px are in
`docs/user-test-2026-12-12/`. There were no console errors and no sideways scroll.
- **Failures found and fixed, each with a regression test:**
  - every chat failed (retired model);
  - about 43 s per call (IPv6);
  - trip days were dated from the prep sessions;
  - the forecast window was off by a day;
  - "Views" was pinned as a place;
  - **T4: an offsite told in chat was not added to the calendar**;
  - that reply then gave UTC times;
  - the reply said "Approve" for a button labelled "Move them";
  - a suggested date for a past date was also in the past.
- **Not covered:** the photo upload (Task 10) and the live voice agent (it needs an ElevenLabs agent ID).

### Speed (built app on the real local API, DEV database over the internet)
| | Laptop: first / revisit | Phone (1.6 Mbps, 150 ms, CPU ×4): first / revisit |
| --- | --- | --- |
| First paint | 0.13–0.38 s / 0.08–0.11 s | 1.3–1.8 s / 0.4–0.6 s |
| Page ready (data shown) | 2.2–4.8 s / 1.6–2.9 s | 3.8–8.1 s / 2.9–4.9 s |
| JS fetched | 125–282 kB / ~1 kB | same / ~1 kB |

Chat: first visible response p95 is **0.39 s**; full plan p95 is **22.3 s** (was 39.7–65 s). The plan
page's slowest part is the trip panel on its first visit (about 15 s while places are geocoded at
1 request/s); after that it comes from the cache.

### SLOs (`docs/EVAL_RESULTS_2026-12-09.md`)
**Before:** 7 PASS / 12 FAIL (night 10 Dec). **After:** **11 PASS / 8 FAIL** (`night11-gpt54`, new models).
- **Newly passing:** recall, routing, critical misclassification, faithfulness 100%, and **plan latency** (22 s).
- **Still failing:** detail pick-up 72%, source attribution 75%, risk 67%, insights 75%, scheduling 89%,
  links 60%, guardrail 67%, escalation 50%.
- G021 has been fixed since the run. G018 (600 kcal) is unstable: the gate said refuse in one run and allow-with-care in the other, where a redirect is expected.

### Production migrations, in order (all additive)
`0019_eval_reports` → `0020_life_areas` → `0021_weekly_checkin` → `0022_lookup_cache`.
DEV (ep-bitter-band) is at 0022. Production was not touched.

### New or changed env vars (`.env.example` updated)
- `LLM_MODEL_SMART` / `LLM_MODEL_FAST` = `gpt-5.4-mini`
- `LLM_MODEL_CRITIC` = `gpt-5.4-nano`
- `LLM_CRITIC_EFFORT` = `none`
- `TEAMS_ENABLED=false`
- `TRIP_EXTRAS_ENABLED=true` (OSM, Open-Meteo and Frankfurter; no keys needed)
- `NET_FORCE_IPV4=false` (true only on broken-IPv6 networks)

### Spend tonight (caps in brackets)
- **OpenAI:** about **$1.6** [$6]. Evals: $0.94 for the full run plus $0.03 for the re-check, metered. User test and spot checks: about $0.6, estimated (not metered).
- **ElevenLabs:** 69 characters [1,500].
- **Unsplash:** about 15 calls [≤40/h].
- **Nominatim:** about 10 requests, at 1 per second.


### QA (`DB_FORCE_IPV4=true QA_REQUIRE_DB=1 ./scripts/qa.sh`, 12 Dec ~03:00)
- **Backend:** ruff and mypy clean, **699 unit** tests pass, and **94 database** tests pass.
- **Frontend:** tsc, eslint and build clean; **183 vitest** tests pass.
- **e2e:** 93 of 94 pass. The one failure was WebKit closing the browser ("Target page … has been
  closed") on `legal.spec.ts` while the machine was at 100 % CPU. Re-run on its own with 1 worker:
  14/14 pass. The same spec run twice in a row failed once more on a different test (a 60 s page-load
  timeout), so this is load flakiness, not a product bug.
- The first QA run found 5 database-test failures, now fixed:
  - 4 Teams tests got 404, because Teams has been hidden by default since Task 3. They now switch it on with a `teams_enabled` fixture.
  - The review-queue test picked up real eval items already in the shared DEV queue. Its own items now carry a marker.

### Known issues
- G018: the crash-diet verdict sometimes comes back as a hard refuse instead of a safe redirect (T10 in the user test did redirect).
- Detail pick-up dropped from 79% to 72% with gpt-5.4-mini.
- The Dubai trip had no stop pins: the model's day titles are generic ("Views and waterfront"). This is correct behaviour, but a weak map.
- The trip panel's first load takes about 15 s.
- e2e under full CPU load: an occasional WebKit crash or page-load timeout. It passes when re-run with `--workers 1`.

### Next step
1. Set the four model env vars on Render and in `.env`, then redeploy.
2. Run the four migrations on production.
3. Review and merge `night/2026-12-11`.
4. Run `./scripts/smoke.sh`.
5. Then work on detail pick-up and the G018 verdict.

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

### Fix run live13 (13 Dec 2026)

- Trip and hotel plans: trip days are whole-day events, errands take 15 to 60 minutes, a task that misses its own
  latest-by date is booked later (before the fixed date), and "you have" and "fits" use one number.
- "At risk" because of time only when the work does not fit; a plan with no work shows neither "Needs 0 h" nor a risk.
- Weekend: from 6 pm on Saturday only Sunday is planned; on Sunday evening AIm offers next weekend.
- Today card: area names start with a capital. A trip's forecast stays inside the trip, otherwise "At risk" and a fix.
- QA: 993 unit, 103 database, 198 frontend and 127 browser tests passed. One browser test (`main-flow`, laptop)
  failed because it runs on a Sunday and "tomorrow" is on the next week page; the test was fixed and passes on both
  devices (that file re-run alone, not the whole suite). gitleaks found no leaks.
- Checked with the real model on DEV: a hotel plan (four 15-minute errands, all booked) and a weekend plan.

### Fix run rag-chat (13 Dec 2026, branch `fix/rag-chat`, merged as PR #9)

Library files were not reachable from the chat (handoff §16 item 0). Now:
- The router is told the titles of the user's Library files (titles only, through `AgentDeps.notes`).
- A chat question from a user who has files is tried on the files first, then goes on to the normal chat
  when nothing relevant is found.
- Answers from Library files cite "[file title, p. N]" (pages from the database).
- "My guide says X, am I on track?" (new intent `notes_progress`) gives the cited fact plus the allow-listed
  progress numbers in one reply. The numbers are checked against the passages and the facts.
- A question about the files that they don't answer gets "Your files don't cover that." and then
  "General tips (not from your files):", never with a page.
- The Library page has an "Ask your files" box and "Ask about this file" on every file. Both use the chat
  endpoint, so the Safety Gate still runs.
- Side-nav links lost an `aria-label` that axe flagged at laptop width.
- Eval: E054-E059 with `evaluation/fixtures/10k_guide_fixture.md`.
- QA: 1008 unit, 103 database, 202 frontend, 130 e2e passed; gitleaks clean. Live router check (6 real
  FAST calls, no database): all six production questions go where they should.

On production after the merge, questions a, b and d were right. Question c ("My guide says how many runs per week?
Am I on track this week?") gave the cited target but no progress numbers: the notes model answered the "on track"
half itself ("I can't tell if you're on track…").

### Fix run rag-hybrid (13 Dec 2026, branch `fix/rag-hybrid`)

- The router splits a `notes_progress` question into `file_question` and `progress_question` (structured
  output). When another intent reaches the hybrid node, code splits it by sentence. Only the file part
  goes to the notes model.
- The notes prompt answers only from the files and never comments on the user's progress. Any sentence
  that still does ("I can't tell if you're on track") is dropped in code, and its citation is kept.
- Progress comes from a new allow-listed query, `sessions_by_area` (sessions planned vs done per goal; the
  service groups them by life area, and a goal without a stored area gets one from its words). The file's
  area comes from its title and the question (`life_areas.area_in_text`: "10K" → Fitness).
- The reply: the cited fact, then "This week: 5 of 8 fitness sessions done (63%).", then a comparison with
  the file's weekly target from `skills/weekly_target.py` ("That meets your guide's 4 times a week."). No
  sessions this week: "You have no fitness sessions planned this week yet." The model writes no progress
  number and gives no verdict.
- Tests: a realistic fake notes model that answers the whole question, including "I can't tell…". The reply
  still has the SQL numbers and the "[AIm 10K Training Guide, p. N]" citation, and no "can't tell".
  The two old hybrid tests now check the template instead of the model's wording. There are also tests for
  the new skill (with a property test: every number comes from the inputs), the query on Postgres, and
  the area totals. Eval item E060 is added.
- Live (real router and notes model, fixed counts): the split was right, the reply had the citation and
  "5 of 8 … (63%)", with no "can't tell".
- QA: 1019 unit, 103 database, 202 frontend and 129 browser tests passed, plus one WebKit onboarding
  test that was flaky (the browser closed on the first try, passed on retry); 16 skipped by design.
  gitleaks found no leaks.

### Waiting for you
- Run E054-E060 in the next eval run.

### Next action

Retake screenshots 02 and 06, then work on plan quality (69.2 → 80).
