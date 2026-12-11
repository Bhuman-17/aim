# AIm v2 redesign (approved design reference, 11 Dec 2026)

Navigation: 4 primary sections + More + profile menu.
- Today (V2Today.dc.html): greeting, Ask AIm box (paperclip, file scope, Talk), My life at a glance (one card per area), balance warning with Preview, Your day, Needs your attention, Sunday check-in.
- Plans (V2Plans.dc.html): all goals grouped/filterable by area (Office, Learning, Travel, Fitness, Family, Personal).
- Plan page (V2PlanDetail.dc.html): photo header with Unsplash credit, tabs Overview / Conversation / Files / Changes.
  Overview: day-by-day with weather, Book and do links, map (Leaflet/OSM), budget in ₹ and local currency, actions.
  Conversation: round-1 answers, "I assumed" editable chips, optional round 2 ("Answer 4 more" / "Skip"), Change my answers, change box.
- Calendar: unchanged layout, area colours.
- Insights (V2Insights.dc.html): one-line weekly summary with Preview a fix, 4 KPI cards, PLAN VS ACTUAL deviation chart per plan (ideal dashed, actual solid, gap shaded, forecast finish, today line, fix CTA), life balance (planned vs done per area), Am I on track? per plan, 12-week consistency heatmap with streak, next-30-days deadlines timeline.
- More → Library (V2Library.dc.html): upload PDFs/photos/screenshots, filter, file cards linked to plans, Ask your files with [p. N]/[photo] citations, quiz and flashcards.
- Teams: hidden in v2 (feature kept in code, behind a flag). Profile menu: You and settings (memory, preferences), Operations (admin/reviewer only), Sign out.
Area colours: Office #2563EB, Learning #4F46E5, Travel #EA580C, Fitness #0D9488, Family #DB2777, Personal #64748B.
Every page has a one-line explanation under its title.
