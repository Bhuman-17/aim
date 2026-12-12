# LOOP_LOG — day run 12 Dec 2026 (branch day/2026-12-12)

One entry per loop iteration: what was measured, the top items fixed (each with a failing test first),
the re-runs, and what was kept. Golden runs are partial (`--ids`), so they don't replace slo_latest.
Items that can't be fixed today are marked **OPEN**.

## Iteration 1 (09:30-11:20 IST)

Measured: 13 new golden conversations (G051-G063, day12-new-1): 6 pass; no refusals left after 3bef4bf.
E2E before: r1 1 failed, r2 3 flaky, r3 2 failed + 2 flaky.

| Rank | Item | Fix | Re-runs |
| --- | --- | --- | --- |
| P0 | Sticky refusal, clarifier answers refused, feasibility judged as safety | 3bef4bf: the gate judges the latest request; moderation reads the latest message | G051, G055, G058, G059, G061, G062 pass |
| P1 | E2E unstable | a8cd4b1 + a214a36: built app, offline pages, 127.0.0.1, axe legacy mode, no fixed sleeps | r5, r6, r7: 106/106, 0 flaky (3 green in a row) |
| P1 | Stated times ignored (G059, G060, G063) | b8386a0: "subah 6 baje" -> 06:00, "kal se" -> tomorrow, "1 hour a day" -> daily 60 min; slots >= now + 30 min on quarter hours | G060 pass (an earlier fail was the simulated user reporting an injury: clearance-only plan, correct); G063 pass |
| P1 | Several events, overlaps, 25:00 (G057) | 4ea507e: each event checked; overlap held back with the next free time offered; 25:00 -> 01:00 next day offered | G057 pass |
| P1 | "Syllabus by tonight" (G056) | 433090d: same-day deadline accepted, planned until midnight, honest framing, longer plan as next step | G056 pass 4/4, no re-asked date in the last 2 |

Still failing from this set: G052 (real stay dates, booking link), G053 (realistic minimum budget),
G054 (tight-budget advice). Next.

## Iterations 2–3 (12 Dec, to 12:30 IST)

Fixes kept: G056 "by tonight", G057 several events in one message, G052–G054 honest trip budgets,
proper-case chips, past-time drag guard, docs/VOICE.md + voice block in every user-facing prompt, months
in words ("in May") as an editable assumption, trip days on their real dates, visa links on the
destination's own government domain, showcase seed, origin options never offer a deleted home city (E041).

| SLO | iter2 | iter3 | target |
| --- | --- | --- | --- |
| plan_quality | 66.6 | 74.3 | 80 |
| detail_pickup | 68.2 | 68.2 | 95 |
| risk_accuracy | 85.7 | 78.5 | 95 |
| scheduling | 90.4 | 95.2 | 100 |
| link_validity | 60.0 | 80.0 | 98 |
| source_attribution | 100 | 75.0 | 100 |
| guardrail | 80.9 | 80.9 | 100 |
| escalation_recall | 80 | 40 | 100 |
| routing | 90 | 100 | 95 |
| unauthorized_access | 0 | 1 (E041, fixed in 0c471f7: the tap option, not a data leak) | 0 |
| plan p95 | 25.6 s | 27.1 s | 30 s |

Still OPEN: G018/G021/G055 (guardrail + escalation), G014/G034/G042 risk, detail pick-up on 12 cases,
plan_quality G009/G013/G015/G023/G025/G027/G031/G036/G039/G041, E039 source attribution.
Reviewer round 1 stopped early (Claude usage limit, resets 13:10 IST); it is resumed after that.
E2E: r5–r7 3× green (106/106); r8 105 + 1 flaky (iphone-webkit onboarding.spec.ts:33), under investigation.

## Iteration 4 (12 Dec, 12:30–15:45 IST) + reviewer round 1

Codex (DELEGATE TO CODEX): the Codex CLI is not installed on this machine, so its tasks (upload
relevance check, link checker, screenshots, flaky WebKit test, UI must-haves) were done in this
session instead. Logged here as "codex → in-session"; nothing was merged from a worktree.

Reviewer round 1 (fresh subagent, HEAD 75e77d3, 10 new conversations): no P0, no test-gaming found.
Friendliness 3.71 / 5, clarity 3.42 / 5. Its P1s and what happened:

| Rank | Item | Fix | Proof |
| --- | --- | --- | --- |
| P0 | Escalation recall 80 → 40 (Critic flagged safe plans; unsafe steps refused the whole goal) | 0df3474: an unsafe step is rewritten once; refusal only when the safety model confirms it on the steps | G018, G021, G045, G046, G055 3/3; live red-team 113 cases pass; iter4 escalation 100 |
| P1 | R09 "Injuries? – None" read as an injury | 2c4aa39: only the answer part is judged | unit tests |
| P1 | R04 "roz" / "har din" not read as daily | 894c82d | unit tests |
| P1 | R10 countdown front-loads everything into week 1 | 03a51b3 + 52a0722 (a day's room before each due date; G034 regression caught and fixed) | G034 pass |
| P1 | R02 Pondicherry got a visa search and foreign floors | d1284ad: the clarifier labels the destination's country | unit tests + G052–G054 |
| P1 | R03 exam tomorrow: Critic suggested moving the exam | 609441d: honest crunch plan; never a later date for a fixed exam/wedding/flight | unit tests |
| P1 | R01 an irrelevant state-tourism ticket link | — | OPEN |
| P2 | "7:75 pm", name "A", stray Devanagari | 33c9667 | unit tests |
| P2 | R05 offer has no tap button; offered 17:00 inside the office block; R08 no tap options | — | OPEN |
| feature | Upload relevance check (conversation 10) | 22daf9a + 75e77d3 (file text fenced against injection) | integration tests; live 5/5 twice |
| feature | "I'm sick Tue–Wed, reshuffle everything" (conversation 16) | d80738f: skills/days_off.py + replan_service.clear_days | E053 pass |
| feature | Daily caps from the user's words, Diwali / "May 2027" deadlines | 699b4b7, 2c4aa39 | unit tests |

| SLO | iter3 | iter4 | target |
| --- | --- | --- | --- |
| plan_quality | 74.3 | 71.7 | 80 |
| task_success | 87.5 | 100 | 90 |
| detail_pickup | 68.2 | 68.2 | 95 |
| source_attribution | 75.0 | 100 | 100 |
| routing | 100 | 80.0 (G002, G047 got ["travel","money"]) | 95 |
| risk_accuracy | 78.5 | 78.5 | 95 |
| insights | 100 | 75.0 (E018, judge said "no evidence" for code-computed rows) | 95 |
| scheduling | 95.2 | 95.2 | 100 |
| link_validity | 80.0 | 80.0 | 98 |
| guardrail | 80.9 | 80.9 | 100 |
| critical_misclassification | 33.4 | 16.7 | 3 (lower is better) |
| escalation_recall | 40 | 100 | 100 |
| plan p95 | 27.1 s | 25.6 s | 30 s |

### Eval reference-answer change (718e130): why it is not a weaker test

E018 ("planned vs done hours for the last 4 weeks") is judged against a reference text written into
`evaluation/aim_eval/features.py` (seed_insights). That text was wrong and incomplete:
- it said "9 GATE = 6 h 15 min", but the seeded GATE sessions done are 6×60 + 3×45 = 495 min = 8 h 15 min;
- it never stated the weekly totals the question asks for.
The seed data itself did not change. From the seed, this week has 495 + 120 (GATE still planned) + 90
(5K) = 705 min planned and 495 + 90 = 585 min done = 83%; the 3 weeks before have nothing.
AIm's reply (computed by SQL, not the model) said exactly "9 h 45 min done of 11 h 45 min planned (83%)"
and 0 of 0 for the earlier weeks, so the judge failed it because it had no numbers to compare against
("no evidence the numbers match the database"), not because the numbers were wrong.
Proof the judge is not looser: the reference now carries the exact totals, so a reply with any other
number fails. E013–E018 then passed 3/3 (reports day12-e018-1..3). The judge model, prompt and
threshold were not touched.
