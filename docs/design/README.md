# AIm design reference (from the "AIm app design" canvas, 8 Dec 2026)

These `.dc.html` files are the approved screen designs. Read them for layout, copy,
colours, spacing and animations; build the real React screens to match them.

| File | Screen |
|---|---|
| Main.dc.html | Home / daily briefing (sidebar, stats, Your day, Needs your attention, Am I on track?, composer, floating buddy) |
| Chat.dc.html | ChatGPT-style chat: picked-up facts, only-missing questions with multi-select, agent progress chips, plan card with Book and do links |
| Landing.dc.html | Public landing page before sign-in |
| Plan.dc.html | Goal page: completion ring, expected vs actual chart, steps with resource links, Assistant / Co-pilot / Autopilot, reminders |
| Admin.dc.html | Operations: Admin (usage, cost, agent health), SLOs (22-row matrix), Reviewer queue |

Design tokens: indigo #4F46E5 (primary), #312E81/#3730A3 (dark indigo text), teal #0EA5A4 (done/success),
amber #D97706 / #B45309 (warning), red #DC2626 (danger), ink #15152B, muted #5B5F78, border #E6E8F0,
page #F5F6FB. Fonts: Space Grotesk (headings), Inter (body). Radius 10–16 px.
Animations respect prefers-reduced-motion. All numbers in the designs are sample data.
