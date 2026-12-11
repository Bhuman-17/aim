"""
Reminders on a real database (migration 0014): "15 min before", "deadline in 3 days", the daily
briefing with a fake mailer, quiet hours, no repeats, and a user only ever sees their own.

Runs reminder_service / jobs.reminders as the `pilot_app` role with row-level security, inside ONE
transaction that is rolled back at the end, so nothing is left behind. No real email is sent.
Skipped when no database is configured (tests/integration/db_target.py).
"""

import uuid
from contextlib import contextmanager
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.jobs import reminders
from app.models.goal import Goal, GoalStatus
from app.models.step import Step
from app.models.work_session import WorkSession
from app.repositories import notification_repository, user_repository
from app.schemas.me_schemas import PreferencesUpdate
from app.services import me_service, reminder_service
from app.skills import weekly_checkin
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


@pytest.fixture()
def db():
    url = (OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def _user(db: Session, email: str | None = None) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|remind-{uuid.uuid4().hex[:8]}", email, "Asha")
    set_current_user(db, user_id)
    return UserContext(db=db, user_id=user_id)


def _goal(ctx: UserContext, deadline_days: float, session_in_minutes: float) -> WorkSession:
    space = user_repository.get_personal_space(ctx.db, ctx.user_id)
    assert space is not None
    goal = Goal(
        space_id=space.id,
        created_by=ctx.user_id,
        domain="test",
        plan_shape="effort",
        title="Reminder test",
        deadline=ctx.now() + timedelta(days=deadline_days),
        priority="medium",
        importance="normal",
        priority_score=50,
        status=GoalStatus.PLANNED,
    )
    ctx.db.add(goal)
    ctx.db.flush()
    step = Step(goal_id=goal.id, position=1, title="Mock test", size="medium", est_minutes=60)
    ctx.db.add(step)
    ctx.db.flush()
    start = ctx.now() + timedelta(minutes=session_in_minutes)
    session = WorkSession(
        step_id=step.id, user_id=ctx.user_id, starts_at=start, ends_at=start + timedelta(hours=1)
    )
    ctx.db.add(session)
    ctx.db.flush()
    return session


def _kinds(ctx: UserContext) -> list[str]:
    return sorted(n.kind for n in notification_repository.latest(ctx.db))


def test_session_and_deadline_reminders_once(db):
    ctx = _user(db)
    _goal(ctx, deadline_days=2, session_in_minutes=10)
    first = reminder_service.run_for_user(ctx, None)
    assert first.created == 2 and _kinds(ctx) == ["deadline_soon", "session_soon"]
    by_kind = {n.kind: n for n in notification_repository.latest(ctx.db)}
    assert (
        by_kind["session_soon"].title == "In 10 min: Mock test"
        and by_kind["session_soon"].link == "/calendar"
    )
    assert by_kind["deadline_soon"].title == "Reminder test is due in 2 days"
    assert notification_repository.unread_count(ctx.db) == 2
    assert reminder_service.run_for_user(ctx, None).created == 0  # never twice


def test_quiet_hours_and_switches(db):
    ctx = _user(db)
    _goal(ctx, deadline_days=2, session_in_minutes=10)
    prefs = user_repository.get_preferences(db, ctx.user_id)
    assert prefs is not None
    now = ctx.now().time()
    prefs.quiet_start = (datetime.combine(ctx.now().date(), now) - timedelta(hours=1)).time()
    prefs.quiet_end = (datetime.combine(ctx.now().date(), now) + timedelta(hours=1)).time()
    db.flush()
    assert reminder_service.run_for_user(ctx, None).created == 0
    prefs.quiet_start = prefs.quiet_end = None
    prefs.reminders_on = False
    db.flush()
    assert reminder_service.run_for_user(ctx, None).created == 0


def test_daily_briefing_goes_to_the_user_once_a_day(db):
    ctx = _user(db, email=f"asha-{uuid.uuid4().hex[:6]}@example.test")
    _goal(ctx, deadline_days=20, session_in_minutes=60)
    prefs = user_repository.get_preferences(db, ctx.user_id)
    assert prefs is not None
    prefs.briefing_hour = 0
    db.flush()
    mailer = FakeMailer()
    assert not reminder_service.run_for_user(ctx, mailer).emailed  # opt-in: off by default
    prefs.briefing_email = True
    db.flush()
    assert reminder_service.run_for_user(ctx, mailer).emailed
    ((to, subject, body),) = mailer.sent
    assert to.endswith("@example.test") and subject.startswith("Your day with AIm")
    assert "Good morning Asha," in body and "You -> Reminders" in body
    assert prefs.briefing_sent_on == ctx.now().date()
    assert not reminder_service.run_for_user(ctx, mailer).emailed and len(mailer.sent) == 1


def test_weekly_checkin_email_is_opt_in_and_goes_once_a_week(db, monkeypatch):
    ctx = _user(db, email=f"asha-{uuid.uuid4().hex[:6]}@example.test")
    _goal(ctx, deadline_days=20, session_in_minutes=-120)  # a session earlier today
    today = ctx.now().date()
    monkeypatch.setattr(weekly_checkin, "checkin_week", lambda _: (today - timedelta(days=3), today))
    monkeypatch.setattr(reminder_service, "email_due", lambda now, sent_on, *_: sent_on != now.date())
    prefs = user_repository.get_preferences(db, ctx.user_id)
    assert prefs is not None
    prefs.briefing_hour = 23  # keep the daily briefing out of this test
    db.flush()
    mailer = FakeMailer()
    reminder_service.run_for_user(ctx, mailer)
    assert mailer.sent == []  # off by default
    me_service.update_preferences(ctx, PreferencesUpdate(weekly_email=True))
    reminder_service.run_for_user(ctx, mailer)
    ((to, subject, body),) = mailer.sent
    assert to.endswith("@example.test") and subject == "Your week with AIm: 0 min done of 1 h"
    assert "0 of 1 sessions done" in body and "weekly check-in" in body
    assert prefs.weekly_sent_on == today
    reminder_service.run_for_user(ctx, mailer)
    assert len(mailer.sent) == 1  # once


def test_run_all_works_per_user_under_row_level_security(db, monkeypatch):
    a = _user(db)
    _goal(a, deadline_days=2, session_in_minutes=10)
    b = _user(db)

    @contextmanager
    def same_transaction():
        yield db

    monkeypatch.setattr(
        reminders.reminder_repository, "reminder_user_ids", lambda _db: [a.user_id, b.user_id]
    )
    assert reminders.run_all(None, session=same_transaction) == 2
    set_current_user(db, b.user_id)
    assert notification_repository.latest(db) == []  # B never sees A's reminders
    set_current_user(db, a.user_id)
    assert len(notification_repository.latest(db)) == 2


def test_reminder_user_ids_returns_only_ids(db):
    ctx = _user(db)
    ids = db.execute(text("SELECT app_reminder_user_ids()")).scalars().all()
    assert ctx.user_id in ids and all(isinstance(i, uuid.UUID) for i in ids)


def test_quiet_hours_need_both_ends(db):
    _user(db)
    with pytest.raises(Exception, match="preferences_quiet_pair"):
        db.execute(text("UPDATE preferences SET quiet_start = '22:00' WHERE user_id = app_current_user_id()"))
        db.flush()


def test_preferences_update_sets_and_clears_quiet_hours(db):
    ctx = _user(db)
    out = me_service.update_preferences(
        ctx, PreferencesUpdate(quiet_start=time(22, 0), quiet_end=time(7, 0), reminder_minutes=30)
    )
    assert (out.quiet_start, out.quiet_end, out.reminder_minutes) == (time(22, 0), time(7, 0), 30)
    out = me_service.update_preferences(ctx, PreferencesUpdate(briefing_email=True))  # quiet hours untouched
    assert out.quiet_start == time(22, 0) and out.briefing_email
    out = me_service.update_preferences(ctx, PreferencesUpdate(quiet_start=None, quiet_end=None))
    assert out.quiet_start is None and out.quiet_end is None
