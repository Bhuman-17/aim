# Glossary — one meaning per word, used in tables, files, API routes and the UI

| Word | Meaning | Table |
| --- | --- | --- |
| **Goal** | What the user wants to achieve, with a deadline ("Agentic RAG project by 13 Jan") | `goals` |
| **Goal type** | study, project, work, trip, personal | `goals.goal_type` |
| **Answer** | A Clarifier question and the user's answer for one goal | `goal_answers` |
| **Step** | One ordered part of a goal (a concept, a task, a trip stop), with a size and minutes | `steps` |
| **Step size** | small / medium / large, chosen by the model; turned into minutes by a skill | `steps.size` |
| **Work session** | A booked block of time to work on a step (called "session" in the UI) | `work_sessions` |
| **Event** | Anything else on the calendar (meeting a friend, college, gym) | `events` |
| **Fixed / flexible** | Fixed events never move; flexible items may be moved by Pilot | `events.kind` |
| **Routine** | A recurring event, stored once with an RRULE | `events.recurrence` |
| **Space** | Where goals and events live: one personal space per user, plus team spaces | `spaces` |
| **Membership / role** | Who is in a space: owner, lead, member, viewer | `memberships` |
| **Preferences** | Working hours, workdays, focus level, sessions per day, approval mode | `preferences` |
| **Plan change** | A proposed or applied set of moved sessions, with before/after for undo | `plan_changes` |
| **Skill (governed skill)** | A pure, tested Python calculator agents call instead of doing maths | `backend/app/skills/` |
| **Clash** | A planned work session that overlaps a new or moved event | (computed) |
| **Free slot** | Free time inside working hours, not in the past, ≥ 30 min | (computed) |
| **Approval mode** | ask = preview then Yes; auto = apply then offer Undo | `preferences.approval_mode` |
