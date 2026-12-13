"""
Progress and insights on a real database (aim-dev): every allow-listed query runs as `pilot_app`,
counts only the asking user's own sessions, and the Progress screen adds up the same way.
One transaction, rolled back at the end.
Skipped when no database is configured (tests/integration/db_target.py).
"""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.guardrails.sql_guard import SqlGuardError
from app.models.goal import Goal, GoalStatus
from app.models.step import Step
from app.models.work_session import WorkSession
from app.repositories import insights_repository, user_repository
from app.services import insights_service, progress_service
from app.skills.periods import Period, period_range
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)


@pytest.fixture()
def db():
    url = (DB_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def _user_with_plan(db: Session, name: str, done_minutes: int) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|{name}-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    ctx = UserContext(db=db, user_id=user_id)
    space = user_repository.get_personal_space(db, user_id)
    assert space is not None
    goal = Goal(
        space_id=space.id,
        created_by=user_id,
        domain="exam",
        plan_shape="effort",
        title=f"{name} goal",
        deadline=ctx.now() + timedelta(days=14),
        priority="medium",
        importance="normal",
        priority_score=50,
        status=GoalStatus.PLANNED,
    )
    db.add(goal)
    db.flush()
    step = Step(goal_id=goal.id, position=1, title="Read", size="medium", est_minutes=240)
    db.add(step)
    db.flush()
    start = ctx.now() - timedelta(hours=3)
    db.add_all(
        [
            WorkSession(
                step_id=step.id,
                user_id=user_id,
                starts_at=start,
                ends_at=start + timedelta(hours=2),
                status="done",
                actual_minutes=done_minutes,
            ),
            WorkSession(
                step_id=step.id,
                user_id=user_id,
                starts_at=start + timedelta(days=2),
                ends_at=start + timedelta(days=2, hours=1),
            ),
        ]
    )
    db.flush()
    return ctx


def test_every_query_runs_and_sees_only_my_sessions(db):
    _user_with_plan(db, "bob", done_minutes=500)  # someone else's busy week
    alice = _user_with_plan(db, "alice", done_minutes=100)
    start, end = period_range(Period.LAST_30_DAYS, alice.now())
    for name in insights_repository.QUERIES:
        result = insights_repository.run_query(db, name, start, end, alice.timezone)
        assert len(result.rows) <= insights_repository.QUERIES[name].max_rows
    done = insights_repository.run_query(db, "time_done", start, end, alice.timezone).rows[0]
    assert done["minutes_done"] == 100 and done["sessions_done"] == 1  # not Bob's 500
    goals = insights_repository.run_query(db, "time_by_goal", start, end, alice.timezone).rows
    assert [g["goal"] for g in goals] == ["alice goal"]
    ahead = period_range(Period.NEXT_7_DAYS, alice.now())
    upcoming = insights_repository.run_query(db, "upcoming_sessions", *ahead, alice.timezone).rows
    assert upcoming[0]["sessions"] == 1 and upcoming[0]["minutes"] == 60
    areas = insights_repository.run_query(db, "sessions_by_area", start, end, alice.timezone).rows
    assert [(r["goal"], r["sessions_planned"], r["sessions_done"]) for r in areas] == [("alice goal", 1, 1)]
    assert insights_service.area_totals(areas) == {"learning": (1, 1)}  # no stored area: "exam" words

    progress = progress_service.get_progress(alice)
    assert [g.title for g in progress.goals] == ["alice goal"]
    assert progress.goals[0].done_minutes == 100 and progress.goals[0].percent == 41


def test_a_bad_time_zone_never_reaches_the_database(db):
    alice = _user_with_plan(db, "carol", done_minutes=10)
    start, end = period_range(Period.THIS_WEEK, alice.now())
    with pytest.raises(SqlGuardError):
        insights_repository.run_query(db, "time_by_weekday", start, end, "UTC'; DROP TABLE goals; --")
