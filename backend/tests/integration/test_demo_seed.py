"""
test_demo_seed.py — The demo account on a real database: seeding writes the three sample goals with
plans, events and facts; seeding again gives the same demo (no duplicates); nobody else's rows are
touched; the nightly reset does nothing on a database where the demo was never seeded.

Called by: pytest (integration; skipped without a database)
Calls:     services/demo_service.py, jobs/demo_reset.py
Tested in: this file

One transaction as pilot_app (row-level security on), rolled back at the end. A throwaway login
stands in for the shared demo login so the real demo account is never changed by tests.
"""

import uuid
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.jobs import demo_reset
from app.repositories import export_repository as rows
from app.repositories import goal_repository
from app.services import demo_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON
from tests.integration.test_replan_flow import _plan, _tomorrow

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)


@pytest.fixture()
def db():
    engine = create_engine((OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1))
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def user(db: Session, name: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|demo-{name}-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    return UserContext(db=db, user_id=user_id)


def test_seed_twice_gives_the_same_demo_and_leaves_others_alone(db: Session) -> None:
    other = user(db, "neighbour")
    _plan(other, [_tomorrow(other, 9)])

    me = user(db, "demo")
    first = demo_service.reset(me)
    second = demo_service.reset(me)
    assert first == second
    assert (first.goals, first.steps, first.events, first.facts) == (3, 18, 6, 4)  # 3 events + 3 trip days
    titles = [g.title for g in goal_repository.list_goals(db)]
    assert sorted(titles) == sorted(["Crack GATE CSE 2027", "Run my first 5K", "Dubai trip with family"])
    assert len(rows.my_sessions(db, me.user_id)) == first.sessions
    assert len(rows.my_events(db, me.user_id)) == 6

    set_current_user(db, other.user_id)
    assert [g["title"] for g in rows.my_goals(db, other.user_id)] == ["Replan test"]


def test_nightly_reset_skips_an_unseeded_database(db: Session, monkeypatch) -> None:
    sub = f"test|demo-nightly-{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(demo_reset, "DEMO_SUB", sub)

    @contextmanager
    def same_session():
        yield db

    assert demo_reset.reset_if_seeded(session=same_session) is False  # never seeded: nothing written
    assert goal_repository.list_goals(db) == []

    demo_service.reset(UserContext(db=db, user_id=get_or_create_user_id(db, sub, None, "Demo")))
    assert demo_reset.reset_if_seeded(session=same_session) is True
    assert len(goal_repository.list_goals(db)) == 3
