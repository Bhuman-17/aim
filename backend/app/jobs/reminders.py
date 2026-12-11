"""
reminders.py — The reminder job: every few minutes, each user's reminders and daily briefing.

Called by: main.py (lifespan: start_scheduler / stop_scheduler, when REMINDER_ENGINE_ENABLED)
Calls:     apscheduler (BackgroundScheduler), db/session.py, repositories/reminder_repository.py
           (user ids), services/reminder_service.py, integrations/mailer.py (build_mailer),
           jobs/demo_reset.py (the nightly demo reset, when DEMO_ENABLED)
Tested in: tests/integration/test_reminders.py (run_all with a fake mailer), tests/unit/jobs/test_scheduler.py

An entry point like a route: it opens one transaction per user, sets row-level security for that
user, and hands over to the service. One user's failure is logged and the others still run.
Several app instances may run it at once: notifications are unique per key, and the worst case for
the briefing is one extra email if two instances send in the same second.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import get_settings
from app.core.user_context import UserContext
from app.db.session import open_session, set_current_user
from app.integrations.mailer import Mailer, build_mailer
from app.jobs import demo_reset
from app.repositories import reminder_repository, user_repository
from app.services import reminder_service

log = logging.getLogger(__name__)
JOB_ID = "aim-reminders"


def run_all(mailer: Mailer | None = None, session: Callable = open_session) -> int:
    """One pass over every user who wants reminders. Returns how many notifications were created."""
    with session() as db:
        user_ids = reminder_repository.reminder_user_ids(db)
    created = 0
    for user_id in user_ids:
        try:
            with session() as db:
                set_current_user(db, user_id)
                user = user_repository.get_user(db, user_id)
                ctx = UserContext(db=db, user_id=user_id, timezone=user.timezone if user else "Asia/Kolkata")
                created += reminder_service.run_for_user(ctx, mailer).created
        except Exception:  # one user's problem must not stop everyone else's reminders
            log.exception("Reminders failed for one user; the others continue.")
    return created


def _tick() -> None:
    run_all(build_mailer(get_settings()))


def start_scheduler() -> BackgroundScheduler | None:
    settings = get_settings()
    if not settings.reminder_engine_enabled:
        return None
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        _tick,
        "interval",
        minutes=settings.reminder_interval_minutes,
        id=JOB_ID,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60,
    )
    if settings.demo_enabled:  # "Explore a demo": reset the shared demo account every night
        scheduler.add_job(
            demo_reset.reset_if_seeded,
            "cron",
            hour=demo_reset.RESET_HOUR,
            minute=demo_reset.RESET_MINUTE,
            timezone=demo_reset.DEMO_TIMEZONE,
            id=demo_reset.JOB_ID,
            max_instances=1,
            coalesce=True,
        )
    scheduler.start()
    log.info("Reminder job every %s min.", settings.reminder_interval_minutes)
    return scheduler


def stop_scheduler(scheduler: BackgroundScheduler | None) -> None:
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
