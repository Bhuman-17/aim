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
