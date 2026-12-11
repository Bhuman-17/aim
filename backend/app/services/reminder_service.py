"""
reminder_service.py — One user's reminders, daily briefing and weekly check-in email, run by the reminder job.

Called by: jobs/reminders.py (every REMINDER_INTERVAL_MINUTES, per user, under row-level security)
Calls:     repositories/reminder_repository.py, repositories/user_repository.py,
           services/progress_service.py (goal_standings, weekly_checkin_for), skills/reminders.py,
           skills/briefing.py, skills/weekly_checkin.py,
           integrations/mailer.py (the Mailer protocol; a fake in tests)
Tested in: tests/integration/test_reminders.py, tests/unit/skills/test_reminders.py,
           tests/unit/skills/test_weekly_checkin.py

Reminders become notifications (the bell). The briefing is an email, opt-in, once a day, to the
user's own address only; so is the weekly check-in (Sunday evening, off by default).
When sending fails it is not marked sent and is tried again next run.
Logs name only what happened, never the email address or the text.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from app.core.user_context import UserContext
from app.integrations.mailer import Mailer, MailNotConfiguredError, MailSendError
from app.models.goal import Goal
from app.models.notification import Notification
from app.models.preference import Preference
from app.repositories import reminder_repository, user_repository
from app.services import progress_service
from app.skills.briefing import BriefingSession, briefing_due, briefing_email
from app.skills.reminders import GoalFact, ReminderPrefs, UpcomingSession, due_reminders
from app.skills.standing import Standing
from app.skills.weekly_checkin import checkin_email, email_due

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReminderRun:
    created: int
    emailed: bool


def run_for_user(ctx: UserContext, mailer: Mailer | None) -> ReminderRun:
    prefs = user_repository.get_preferences(ctx.db, ctx.user_id)
    if prefs is None:
        return ReminderRun(0, False)
    now = ctx.now()
    rules = ReminderPrefs(
        reminders_on=prefs.reminders_on,
        reminder_minutes=prefs.reminder_minutes,
        deadline_days=prefs.deadline_days,
        at_risk_alerts=prefs.at_risk_alerts,
        quiet_start=prefs.quiet_start,
        quiet_end=prefs.quiet_end,
    )
    rows = reminder_repository.planned_sessions(
        ctx.db, ctx.user_id, now, now + timedelta(minutes=prefs.reminder_minutes, seconds=1)
    )
    sessions = [UpcomingSession(str(r.id), r.title, r.starts_at) for r in rows]
    own = [(g, s) for g, s in progress_service.goal_standings(ctx) if g.created_by == ctx.user_id]
    goals = [GoalFact(str(g.id), g.title, g.deadline, s.label == "at risk", s.fix) for g, s in own]
    created = 0
    for r in due_reminders(now, rules, sessions, goals):
        added = reminder_repository.add_if_new(
            ctx.db,
            Notification(
                user_id=ctx.user_id, kind=r.kind, title=r.title, body=r.body, dedupe_key=r.key, link=r.link
            ),
        )
        created += int(added)
    briefed = _briefing(ctx, prefs, now, own, mailer)
    _weekly(ctx, prefs, now, mailer)
    return ReminderRun(created, briefed)


def _briefing(
    ctx: UserContext,
    prefs: Preference,
    now: datetime,
    own: list[tuple[Goal, Standing]],
    mailer: Mailer | None,
) -> bool:
    if not prefs.briefing_email or mailer is None:
        return False
    if not briefing_due(now, prefs.briefing_hour, prefs.briefing_sent_on, prefs.quiet_start, prefs.quiet_end):
        return False
    user = user_repository.get_user(ctx.db, ctx.user_id)
    if user is None or not user.email:
        return False
    start = datetime.combine(now.date(), time.min, ctx.tz)
    rows = reminder_repository.planned_sessions(ctx.db, ctx.user_id, start, start + timedelta(days=1))
    subject, body = briefing_email(
        user.display_name,
        now.date(),
        [BriefingSession(r.title, r.starts_at, r.ends_at) for r in rows],
        [s.sentence(g.title) for g, s in own],
        ctx.tz,
    )
    try:
        mailer.send(user.email, subject, body)
    except MailNotConfiguredError:
        log.info("Daily briefing skipped: email is not configured.")
        return False
    except MailSendError as error:
        log.warning("Daily briefing not sent (%s); will try again next run.", error)
        return False
    prefs.briefing_sent_on = now.date()
    ctx.db.flush()
    return True


def _weekly(ctx: UserContext, prefs: Preference, now: datetime, mailer: Mailer | None) -> bool:
    """The opt-in weekly check-in email (skills/weekly_checkin.py): Sunday evening, once a week."""
    if not prefs.weekly_email or mailer is None:
        return False
    if not email_due(now, prefs.weekly_sent_on, prefs.quiet_start, prefs.quiet_end):
        return False
    user = user_repository.get_user(ctx.db, ctx.user_id)
    week = progress_service.weekly_checkin_for(ctx)
    if user is None or not user.email or week is None:
        return False
    subject, body = checkin_email(user.display_name, week, prefs.area_names or {})
    try:
        mailer.send(user.email, subject, body)
    except MailNotConfiguredError:
        log.info("Weekly check-in skipped: email is not configured.")
        return False
    except MailSendError as error:
        log.warning("Weekly check-in not sent (%s); will try again next run.", error)
        return False
    prefs.weekly_sent_on = now.date()
    ctx.db.flush()
    return True
