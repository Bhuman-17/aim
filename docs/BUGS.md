# Bugs found in the exploratory pass (E14)

Found by driving the real app (local backend on Neon DEV + Vite) with Playwright MCP at 1440 px and 375 px,
signed in as a throwaway local user (`LOCAL_USER_SUB=local|night-e14`, process-only override) so no real
goals were touched. Each fixed bug has a regression test that fails without the fix.

| # | Severity | Where | What happened | Fix | Regression test |
| --- | --- | --- | --- | --- | --- |
| 1 | minor | Chat, while AIm works | The working line was a `<p>` holding the Lottie plane (a `<div>`): invalid HTML, React console error on every plan. | The line is a `<div role="status">`. | `frontend/src/pages/ChatPage.test.tsx` "E14 bug 1" |
| 2 | moderate | Question cards | "Other" showed twice when the model listed its own "Other" (the app always adds one). | `clarifier_agent.tap_options` drops the model's "Other"/"Something else", blanks and repeats; a question left with < 2 options is skipped. | `backend/tests/unit/agents/test_clarifier_agent.py` |
| 3 | minor | Chat step chips | "Building your plan" appears twice when the fix-up pass runs: duplicate React keys (console error, possible lost chip). | Key is index + text (the list only grows). | `ChatPage.test.tsx` "E14 bug 3" |
| 4 | **serious** | Routine plans (fitness) | Tapping "No injuries, outdoor runs" matched the injury rule ("injuries"): AIm added the see-a-doctor note, blocked the first 7 days, lost week 1's sessions, and a plan with 808 h free said "Doesn't fit" and "at risk, tight". Screenshot: `bugs/e14-02-plan-1440.png`. | (a) `care_rules.has_injury` ignores negated mentions ("no injuries", "not injured", "injury-free", "without pain") per clause, so "No injuries but my ankle is swollen" still counts. (b) After a real rest week the routine's weeks start after the rest (and the free time read runs that much longer) instead of losing week 1. | `backend/tests/unit/skills/test_care_rules.py`, `backend/tests/unit/services/test_plan_service.py` |

Screenshots: `docs/bugs/`.
