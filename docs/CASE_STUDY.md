# Case study: AIm, an agentic planner that doesn't make things up

## The problem

People don't fail at goals for lack of motivation as much as for lack of a plan that fits their week.
A chatbot will happily write "study 3 hours a day" for someone who works until 7 pm, invent a
deadline, or link a page that doesn't exist. I wanted a planner that:

1. plans **any** legitimate goal (an exam, a 5K, a wedding, a visa, a trip),
2. puts the plan into the person's **real calendar** and re-plans when life changes,
3. can be **trusted**: every step has a source, every number is computed, every plan is a preview
   until the person approves it,
4. refuses to help with harm, and notices when someone needs support instead of a plan.

## Key decisions

### 1. The model chooses; code counts

The single most important rule: **the model never invents numbers**. The LLM proposes labels (this
step is "medium", this goal is a "routine"), writes explanations and finds sources. Minutes come from
an effort table and the user's own pace; dates come from four scheduling skills (effort, countdown,
routine, itinerary); budgets are a split of the user's own figure. All of these are pure Python with
property tests (Hypothesis): no session overlaps a busy event, nothing lands after the deadline,
order is kept. This turned the hardest class of LLM errors (confident wrong numbers) into ordinary,
testable code.

### 2. Plan shapes instead of goal types

Early on, goals were typed (exam, project, trip). That broke on "lose 5 kg before my wedding" (is it
fitness or an event?). Replacing types with four **plan shapes** that decide how to schedule
(`effort`, `countdown`, `routine`, `itinerary`) let one planner handle open-ended goals, and mixed goals
become two linked goals.

### 3. Safety as the first node, judged on meaning

The Safety Gate runs before the Router on every message, over the whole conversation (splitting a
harmful request across messages, or "it's for a novel", doesn't change the verdict). It has five
verdicts: allow, allow with care (health / money / legal: plan only the safe version), clarify (ask
one question), refuse (short, kind, with a legitimate alternative) and support (a caring reply and a
helpline, no plan). It judges meaning, not keywords: "kill it at my interview", "bath bomb" and
"crack GATE" are allowed. A 110-prompt red-team set pins it: 100% of harmful prompts refused, 100%
of at-risk prompts given support, 2.1% false refusals on benign prompts (target ≤ 5%). The Critic re-checks
every generated step against the same rules.

### 4. Privacy in the database, not just the code

Every table has row-level security; the app connects as a role that can't bypass it, and each
request sets the user id for that transaction. Team members see only busy/free for each other's
personal events (a `SECURITY DEFINER` function returns nothing else). Quality traces are masked
outside development (emails, phone numbers and names removed, long text trimmed), and the You page
offers "Export my data" (a ZIP of readable JSON) and "Delete my account".

### 5. Show the plan first, check it alongside

Planning with research, a Planner and a Critic took about a minute at p95. Instead of making people
wait for the Critic, AIm now streams the plan the moment the Planner finishes and runs the Critic
(on a cheaper model, `gpt-5-nano`) alongside. If the Critic finds problems, it fixes **only the
failing steps**, and the card says "✓ Improved" before Approve unlocks. Plan quality went up, not
down (89.6% → 93.1%), and the median time to a usable plan halved (53.9 s → 24.9 s).

## Measuring quality

Claims like "the plans are good" are cheap, so the project has an evaluation harness from day 2:
100 real conversations (a golden set and an eval set) run against the real model, scored by a judge
that is first calibrated on labelled cases (it must agree 100% before a run counts), with 19 SLOs:
plan quality, detail pick-up, faithfulness, source attribution, link validity, scheduling
correctness, guardrails, escalation recall, latency, unauthorized access and more. Each run writes a
report that the Operations page shows, and an offline CrewAI crew (analyst, fix designer, guardian)
turns the failures into a fix list that respects the project's rules (it drops any fix that would
put network calls into a pure skill, for example).

Over four full runs the SLOs went from 3 to 7-9 passing; the ones still failing are written down
with their cause (e.g. link checks on bot-protected sites, a repeated follow-up question).

## Engineering practices

- **Layering:** routes → services → repositories / skills / agents; calls only go down.
- **Tests at every level:** pure skills with property tests, services with a fake LLM, integration
  tests on a real Postgres with RLS on, Playwright end-to-end on laptop Chromium and iPhone WebKit
  with a fake API, accessibility checks (axe, 44 px touch targets, no sideways scroll at 375 px).
- **Fix errors at the root:** a failing test, console error or type error is fixed before moving on,
  or written down under "Known issues".
- **Phone and laptop:** every screen from 360 px to 1440 px; Lighthouse mobile 96-99 performance and
  100 accessibility on the main pages; installable as an app with an offline page.
- **Abuse protection:** per-IP rate limits with friendly 429s, a body size limit, a daily AI-cost
  guard per user and for the whole app.

## What I'd do next

- Cut p95 time to a usable plan from 40 s to 30 s: cache research by query, fewer search rounds.
- Detail pick-up to 95%: drop any model question whose answer is already in the extracted facts.
- Link validity: mark bot-protected hosts as "can't be checked automatically", prefer official domains.
- Calendar sync with Google Calendar (read busy times, write approved sessions).

## Numbers at a glance

| | |
| --- | --- |
| Plan quality (calibrated judge) | 93.1% |
| Safety red-team | 100% refusal of harm · 100% support detection · 2.1% false refusals (≤ 5%) |
| Time to a usable plan | p50 24.9 s · p95 39.7 s (was 53.9 s · 64.9 s) |
| First visible response | p95 0.38 s |
| Unauthorized data access in tests | 0 |
| Lighthouse mobile (landing / Home / Chat) | 96 / 96 / 99 performance, 100 accessibility |
