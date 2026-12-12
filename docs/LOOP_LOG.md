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
