# app/jobs

Background entry points, like routes but started by a timer instead of a request. Each job opens its
own transaction per user, sets row-level security for that user, and calls a service. No logic here.

| File | What it does |
| --- | --- |
| `reminders.py` | Every `REMINDER_INTERVAL_MINUTES` (APScheduler, in-process, started in `main.py`'s lifespan when `REMINDER_ENGINE_ENABLED`): "15 min before", "deadline in N days" and "goal at risk" notifications, and the opt-in daily briefing email (`services/reminder_service.py`). Safe on several instances: notifications are unique per dedupe key. |
| `demo_reset.py` | Nightly at 03:30 IST (added to the same scheduler when `DEMO_ENABLED=true`): resets the read-only demo account with `services/demo_service.py`, only if it was seeded on this database (`scripts/seed_demo.py`); otherwise changes nothing. |

Tests never start the scheduler (`tests/conftest.py` sets `REMINDER_ENGINE_ENABLED=false`); they call
`run_all()` directly with a fake mailer.
