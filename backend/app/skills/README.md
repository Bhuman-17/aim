# app/skills/

Governed skills: pure, tested calculators. No database, no network, no model. Every number AIm shows comes from here. `registry.py` lists which agent may call which skill. Each file has a matching test in `tests/unit/skills/`.

Scheduling by plan shape: `scheduler.py` (effort), `backward_scheduler.py` (countdown: latest-by dates from fixed lead-time shares), `routine_planner.py` (routine: progression table + placement). `replanner.py` re-books only what changed (clash, shorten, missed work), keeping order, deadline and done minutes; at most `MAX_CASCADE` later sessions shift, otherwise order is relaxed for that one session and flagged. `recurrence.py` expands repeating events (skipping deleted / moved occurrences) and works out a moved series. `plan_inputs.py` holds the fixed questions each shape needs (dates, level, sessions per week, weeks) and parses the answers.
- `progress.py`: Progress screen numbers: done minutes per session, summary + pace, burndown vs ideal, planned vs done per week, step progress.
- `periods.py`: period labels ("last_week") -> exact [start, end) in the user's time zone (the Insights agent picks labels, never dates).
- `feasibility.py`: realistic / at_risk / unrealistic from the time numbers, the Critic's scope label and the wellbeing check (worst wins), with one concrete fix.
- `stated_answers.py`: checks the values the Clarifier extracted (a past date becomes a question) before they count as answers; turns relative time ("in 30 days", "by the end of this month") into the date.
- `typed_answers.py`: reads what people type into the fixed questions ("in 1 month", "2 din", "this weekend"), so a typed answer is never asked again.
- `stay_rules.py`: hotel goals: the per-night budget question, and only hotel names that stand in the search results.
- `question_filter.py`: drops a Clarifier question whose subject is already known (facts grouped by meaning) and sets the per-round question cap.
- `link_builder.py`: "Book and do" links. URL templates (Google Flights with IATA codes and dates, Booking.com with check-in/out, IRCTC, Google Maps transit) filled only with facts the user gave, source `template`; links from search results (`search: <query>`), visa links only on government domains. The model never writes a URL.
- `budget.py`: parses the user's stated budget ("₹3 lakh", "15k each") and splits it with the playbook's fixed percentages; the lines always add up to the total.
- `memory_rules.py`: what the Memory Keeper may save (clean keys, no health details unless the user asked to remember them) and which questions saved facts already answer.
- `chat_title.py`: chat titles, sentence case and ≤ 40 characters ("Dubai family trip, 25–31 Dec"); names the user capitalised, acronyms and numbers keep their case; dates only from the user's facts.
- `goal_edit.py`: rules for editing a booked plan: the new step list (a step with done work can't be removed), remaining minutes, scheduler rules for "N hours a day", the deadline check, the budget rescaled with the same split, and the plain-words change lines for the preview.
- `spoken_text.py`: a reply turned into words to speak (no Markdown, links, citations or emoji), cut at a sentence end.
- `photo_query.py`: which itinerary steps are day cards ("Day 2: Old Dubai") and their photo search words (at most 6 per plan).
- `display_name.py`: the name AIm may call someone. Never an email or a "+tag" handle; token claims `name` → `given_name` → `nickname`, else None and the app asks once.
- `autonomy.py`: assistant / co-pilot (default) / autopilot. Autopilot applies a re-plan only when every moved session is 30 min or less; otherwise it waits for the user.
- `ics_export.py`: a goal's booked sessions as an .ics file (icalendar), stable UIDs (`<session id>@aim`, so re-importing updates), optional reminder 10/15/30/60 min before each session. Times come only from the database.
- `standing.py`: "Am I on track?" in words (on track / ahead / slightly behind / at risk) from work done vs time gone, with a sessions-per-week fix.
- `reminders.py`: which reminders are due ("15 min before", "deadline in N days", "goal at risk" weekly), their dedupe keys, quiet hours (may cross midnight).
- `briefing.py`: the opt-in daily briefing email: due once a day from the chosen hour, outside quiet hours; plain text from sessions and standings.
- `weekly_clashes.py`: a weekly commitment the user mentioned ("mock every Saturday") that falls inside a plan's fixed dates.
- `weekly_target.py`: a "file fact + my progress" reply: the weekly target a cited file fact states ("Run 4 times per week"), this week's progress line ("This week: 5 of 8 fitness sessions done (63%).") and the comparison of the two, by fixed rules.
- `life_areas.py`: the six life areas (Office, Learning, Travel, Fitness, Family, Personal): `area_for()` from the goal's words then the playbook (never the model), user renames, this week's time per area, the balance warning, the 12-week heatmap, the streak (and best streak), this week's sessions done/due, points behind the ideal line and a forecast finish date.
- `weekly_checkin.py`: the Sunday check-in (which week, counted per area, best day, the area that slipped) for the card on Today and the opt-in weekly email (Sunday from 18:00, once a week, never in quiet hours).
- `trip_extras.py`: a trip's place from its title, the place each day card names, its pin number, which days Open-Meteo can forecast (16 days), the local currency per country, rupees to local money. Coordinates, weather and rates come from outside services, never the model.
- `care_rules.py`: fixed notes decided by code: injury -> a fixed first step "See a doctor or physiotherapist" and NOTHING else booked until the user says they're cleared (`has_clearance`, `with_clearance_step`; plan_service books only the check-up); a money goal's monthly saving figure; "AIm can't book or pay".
- `trace_mask.py`: what quality traces (Langfuse) may keep outside development: emails, phone numbers and cued names become [email] / [phone] / [name], long text is trimmed with its length; numbers, labels and timings stay. A negated injury ("no injuries") is not an injury (`care_rules.has_injury`).
- `data_export.py`: rows → readable JSON (ids and dates as ISO strings), steps nested under their goal, a deterministic ZIP with a README.
- `demo_data.py`: the demo account's fixed sample goals (GATE / 5K / Dubai), real public sources, minutes from `effort_estimator`, sessions laid out around today (past done, one missed).
- `assumptions.py`: the "I assumed…" chips with round 1's questions (saved memory such as the home city, playbook defaults such as plan length), never health details; an edited chip comes back as `assumed_<key>` and replaces the assumption.
- `busy_time.py`: checks a busy time from the chat before it goes into the calendar: a real date that isn't past, HH:MM times as the user said them, end after start; "all day" = 00:00-23:59.
- `days_off.py`: which days "I'm sick Tue–Wed" / "off Friday to Sunday" / "till Thursday" means (first and last date, at most 14 days); the replan agent then moves every session on them after the last day.
