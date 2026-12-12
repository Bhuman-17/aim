"""
Re-plan flow on a real database: an event clashes -> proposal -> approve -> undo; a missed session -> rebook.

Runs the real services (calendar_service, replan_service) as the `pilot_app` role with row-level
security, inside ONE transaction that is rolled back at the end, so nothing is left behind.
Skipped when no database is configured (tests/integration/db_target.py).
"""

import uuid
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.models.goal import Goal, GoalStatus
from app.models.step import Step
from app.models.work_session import WorkSession
from app.repositories import user_repository
from app.schemas.event_schemas import EventCreate
from app.schemas.replan_schemas import SessionMark
from app.services import calendar_service, replan_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)


@pytest.fixture()
def ctx():
    url = (DB_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)  # Neon wake-up / DNS hiccups
    with Session(engine) as db:
        db.execute(text("SET LOCAL ROLE pilot_app"))
        user_id = get_or_create_user_id(db, f"test|replan-{uuid.uuid4().hex[:8]}", None, "Replan")
        set_current_user(db, user_id)
        context = UserContext(db=db, user_id=user_id)
        prefs = user_repository.get_preferences(db, user_id)
        if prefs is not None:  # a predictable day: 06:30-23:00, every day, ask before moving
            prefs.day_start, prefs.day_end, prefs.work_weekdays = time(6, 30), time(23, 0), list(range(7))
            prefs.approval_mode, prefs.max_sessions_per_day = "ask", 3
        yield context
        db.rollback()
    engine.dispose()


def _plan(ctx: UserContext, starts: list[datetime]) -> list[WorkSession]:
    space = user_repository.get_personal_space(ctx.db, ctx.user_id)
    assert space is not None
    goal = Goal(
        space_id=space.id,
        created_by=ctx.user_id,
        domain="test",
        plan_shape="effort",
        title="Replan test",
        deadline=ctx.now() + timedelta(days=10),
        priority="medium",
        importance="normal",
        priority_score=50,
        status=GoalStatus.PLANNED,
    )
    ctx.db.add(goal)
    ctx.db.flush()
    step = Step(goal_id=goal.id, position=1, title="Read chapter 1", size="medium", est_minutes=120)
    ctx.db.add(step)
    ctx.db.flush()
    sessions = [
        WorkSession(step_id=step.id, user_id=ctx.user_id, starts_at=s, ends_at=s + timedelta(hours=1))
        for s in starts
    ]
    ctx.db.add_all(sessions)
    ctx.db.flush()
    return sessions


def _tomorrow(ctx: UserContext, hour: int) -> datetime:
    day = (ctx.now() + timedelta(days=1)).date()
    return datetime.combine(day, time(hour, 0), ctx.tz)


def test_clash_propose_approve_undo(ctx):
    (session,) = _plan(ctx, [_tomorrow(ctx, 18)])
    original = (session.starts_at, session.ends_at)

    created = calendar_service.add_event(
        ctx, EventCreate(title="Dinner", starts_at=_tomorrow(ctx, 18), ends_at=_tomorrow(ctx, 19))
    )
    change = created.plan_change
    assert change is not None and change.status == "proposed"
    (item,) = change.items
    assert item.action == "move" and item.new and change.fits
    assert session.starts_at == original[0]  # nothing moves before approval

    applied = replan_service.approve(ctx, change.id)
    assert applied.status == "applied"
    ctx.db.refresh(session)
    assert session.starts_at == item.new[0].starts_at
    assert not (session.starts_at < _tomorrow(ctx, 19) and _tomorrow(ctx, 18) < session.ends_at)

    undone = replan_service.undo(ctx, change.id)
    assert undone.status == "undone"
    ctx.db.refresh(session)
    assert (session.starts_at, session.ends_at) == original

    # The plan page's Changes tab finds the re-plan through the moved session.
    goal_id = ctx.db.get(Step, session.step_id).goal_id
    (listed,) = replan_service.list_for_goal(ctx, goal_id)
    assert listed.id == change.id and listed.status == "undone" and listed.created_at is not None


def test_missed_session_is_rebooked(ctx):
    (session,) = _plan(ctx, [ctx.now() - timedelta(hours=3)])
    result = replan_service.mark_session(ctx, session.id, SessionMark(status="missed"))
    assert result.session.status == "missed"
    change = result.plan_change
    assert change is not None and change.items[0].action == "rebook"
    assert sum(int((n.ends_at - n.starts_at).total_seconds() // 60) for n in change.items[0].new) == 60

    replan_service.approve(ctx, change.id)
    replan_service.undo(ctx, change.id)  # removes the new session, keeps "missed"
    ctx.db.refresh(session)
    assert session.status == "missed"


def test_stale_proposal_is_refused(ctx):
    (session,) = _plan(ctx, [_tomorrow(ctx, 18)])
    change = calendar_service.add_event(
        ctx, EventCreate(title="Call", starts_at=_tomorrow(ctx, 18), ends_at=_tomorrow(ctx, 19))
    ).plan_change
    assert change is not None
    session.starts_at += timedelta(minutes=5)  # the user dragged it meanwhile
    session.ends_at += timedelta(minutes=5)
    ctx.db.flush()
    from app.core.errors import ConflictError

    with pytest.raises(ConflictError):
        replan_service.approve(ctx, change.id)


def test_a_new_repeating_event_replans_every_clashing_session(ctx):
    day_after = _tomorrow(ctx, 18) + timedelta(days=1)
    sessions = _plan(ctx, [_tomorrow(ctx, 18), day_after])
    created = calendar_service.add_event(
        ctx,
        EventCreate(
            title="Evening class",
            starts_at=_tomorrow(ctx, 18),
            ends_at=_tomorrow(ctx, 19),
            recurrence="FREQ=DAILY",
        ),
    )
    assert {c.session_id for c in created.clashes} == {str(s.id) for s in sessions}
    change = created.plan_change
    assert change is not None and change.status == "proposed"
    assert {i.session_id for i in change.items} == {str(s.id) for s in sessions}
    first_class_day = _tomorrow(ctx, 18).date()
    for item in change.items:  # the new times avoid the class on every day it happens
        for new in item.new:
            local = new.starts_at.astimezone(ctx.tz)
            if local.date() < first_class_day:
                continue  # no class today (the series starts tomorrow): any free time today is fine
            class_start = local.replace(hour=18, minute=0, second=0, microsecond=0)
            assert not (new.starts_at < class_start + timedelta(hours=1) and class_start < new.ends_at)


def test_clear_today_moves_the_rest_of_the_day_after_today(ctx, monkeypatch):
    morning, evening = _tomorrow(ctx, 10), _tomorrow(ctx, 18)  # read the real clock before faking it
    later_today, next_day = _plan(ctx, [evening, evening + timedelta(days=1)])
    monkeypatch.setattr(type(ctx), "now", lambda self: morning)  # "today" is tomorrow 10:00
    change = replan_service.clear_today(ctx)
    assert change is not None and change.status == "proposed"
    (item,) = change.items  # only today's session moves
    assert item.session_id == str(later_today.id) and item.action == "move"
    assert all(n.starts_at.astimezone(ctx.tz).date() > morning.date() for n in item.new)
    assert replan_service.clear_today(ctx) is not None  # proposing twice is fine; nothing moved yet
    assert next_day.starts_at.date() != morning.date()


def test_sick_for_two_days_moves_every_session_on_them_after_the_last_day(ctx):
    """User-test conversation 16: "I'm sick Tue–Wed, reshuffle everything"."""
    d1 = _tomorrow(ctx, 18)
    d2, d3 = d1 + timedelta(days=1), d1 + timedelta(days=2)
    on_d1, on_d2, after = _plan(ctx, [d1, d2, d3])
    original = {s.id: (s.starts_at, s.ends_at) for s in (on_d1, on_d2, after)}
    change = replan_service.clear_days(ctx, d1.date(), d2.date())
    assert change is not None and change.status == "proposed"
    assert "You're off" in change.reason
    moved = {i.session_id for i in change.items if i.action != "keep"}
    assert moved == {str(on_d1.id), str(on_d2.id)}  # the day after stays put
    for item in change.items:
        for new in item.new:
            assert new.starts_at.astimezone(ctx.tz).date() > d2.date()  # never on a sick day
    replan_service.approve(ctx, change.id)
    replan_service.undo(ctx, change.id)
    for s in (on_d1, on_d2, after):
        ctx.db.refresh(s)
        assert (s.starts_at, s.ends_at) == original[s.id]  # undo restores the calendar exactly


def test_two_separate_days_off_leave_the_day_between_alone(ctx):
    """ "Off Tue and Thu": Wednesday's session stays; the others never land on a day off."""
    d1 = _tomorrow(ctx, 18)
    d2, d3 = d1 + timedelta(days=1), d1 + timedelta(days=2)
    on_d1, between, on_d3 = _plan(ctx, [d1, d2, d3])
    change = replan_service.clear_days(ctx, d1.date(), d3.date(), only=[d1.date(), d3.date()])
    assert change is not None
    assert {i.session_id for i in change.items if i.action != "keep"} == {str(on_d1.id), str(on_d3.id)}
    assert all(n.starts_at.astimezone(ctx.tz).date() > d3.date() for i in change.items for n in i.new)


def test_clear_today_with_nothing_left_today_changes_nothing(ctx, monkeypatch):
    late, next_evening = _tomorrow(ctx, 23), _tomorrow(ctx, 18) + timedelta(days=1)
    _plan(ctx, [next_evening])
    monkeypatch.setattr(type(ctx), "now", lambda self: late)
    assert replan_service.clear_today(ctx) is None


def test_missed_days_are_re_spread_once(ctx):
    sessions = _plan(ctx, [ctx.now() - timedelta(days=2), ctx.now() - timedelta(days=1)])
    for s in sessions:
        s.status, s.actual_minutes = "missed", 0
    ctx.db.flush()
    change = replan_service.respread_missed(ctx)
    assert change is not None and len(change.items) == 2
    assert all(i.action == "rebook" for i in change.items)
    assert replan_service.respread_missed(ctx) is None  # already re-booked by the proposal


def test_busy_time_told_in_chat_is_reported_in_the_users_time_zone(ctx):
    """T4 (user test 12 Dec): the reply said 03:30-13:30 (UTC) for a 09:00-19:00 offsite in India."""
    from contextlib import contextmanager

    from app.services.chat_service import ChatReplanner

    @contextmanager
    def open_ctx():
        yield ctx

    day = (ctx.now() + timedelta(days=2)).date().isoformat()
    out = ChatReplanner(open_ctx).add_busy("Office offsite", day, "09:00", "19:00", False)
    assert out["event"]["starts_at"].startswith(f"{day}T09:00:00+05:30")
    assert out["event"]["ends_at"].startswith(f"{day}T19:00:00+05:30")


def test_busy_on_lists_the_days_events_in_the_users_clock_not_its_sessions(ctx):
    """R05: the time offered for an overlap must miss the office block already in the calendar."""
    from contextlib import contextmanager

    from app.services.chat_service import ChatReplanner

    @contextmanager
    def open_ctx():
        yield ctx

    day = (ctx.now() + timedelta(days=2)).date()
    _plan(ctx, [datetime.combine(day, time(19, 0), ctx.tz)])
    calendar_service.add_event(
        ctx,
        EventCreate(
            title="Office",
            starts_at=datetime.combine(day, time(9, 30), ctx.tz),
            ends_at=datetime.combine(day, time(18, 0), ctx.tz),
        ),
    )
    assert ChatReplanner(open_ctx).busy_on(day.isoformat()) == [("Office", "09:30", "18:00")]
