"""
Team management on a real database (needs migration 0006): delete a team, unshare a goal, leave.

Proves:
  * non-owners (member, lead) can't delete the team or unshare a goal: neither through the service
    nor by calling the database functions directly, and the `spaces` policy no longer lets a member
    delete the team row or make themselves its owner;
  * deleting a team never deletes anyone's goal, steps or sessions: shared goals go back to their
    creators with every step and session; personal goals are untouched; team events go back to
    the people who added them;
  * unsharing keeps the goal, its steps and its sessions;
  * leaving takes your shared goals back with you and hands your steps on the team's other goals
    back to their creators; the owner can't leave.

One transaction per test, rolled back at the end; a fake mailer (no email is sent).
Skipped when no database is configured, or when the database is not at this code's newest
migration (tests/integration/db_target.py).
"""

import uuid
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.errors import ForbiddenError, NotFoundError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.models.event import Event
from app.models.goal import Goal, GoalStatus
from app.models.step import Step
from app.models.work_session import WorkSession, WorkSessionStatus
from app.repositories import user_repository
from app.schemas.event_schemas import EventCreate
from app.schemas.team_schemas import InviteCreate, InviteRole
from app.services import calendar_service, team_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)


class FakeMailer:
    def send(self, to: str, subject: str, body: str) -> None:
        pass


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


class People:
    def __init__(self, db: Session) -> None:
        self.db = db
        tag = uuid.uuid4().hex[:8]
        self.ids = {
            name: get_or_create_user_id(db, f"test|{name}-{tag}", f"{name}-{tag}@example.com", name.title())
            for name in ("alice", "bob", "carol")
        }
        self.emails = {name: f"{name}-{tag}@example.com" for name in self.ids}
        for name in self.ids:
            prefs = user_repository.get_preferences(db, self.ids[name])
            if prefs is not None:
                prefs.day_start, prefs.day_end, prefs.work_weekdays = time(8, 0), time(20, 0), list(range(7))

    def as_(self, name: str) -> UserContext:
        set_current_user(self.db, self.ids[name])
        return UserContext(db=self.db, user_id=self.ids[name])

    def personal(self, name: str) -> uuid.UUID:
        space = user_repository.get_personal_space(self.db, self.as_(name).user_id)
        assert space is not None
        return space.id


@pytest.fixture()
def people(db):
    return People(db)


def _team(people: People, members: dict[str, InviteRole]) -> uuid.UUID:
    """Alice's team with the given members ({"bob": "member", "carol": "lead"})."""
    team = team_service.create_team(people.as_("alice"), "Launch crew")
    for name, role in members.items():
        invite = InviteCreate(email=people.emails[name], role=role)
        out = team_service.invite(people.as_("alice"), team.id, invite, FakeMailer())
        assert out.link
        team_service.accept_invite(people.as_(name), out.link.rsplit("/", 1)[1])
    return team.id


def _goal(people: People, owner: str, title: str) -> tuple[Goal, Step, WorkSession, WorkSession]:
    """A planned goal in the owner's personal space: one step, a future planned session and a past
    done session, both the owner's."""
    ctx = people.as_(owner)
    goal = Goal(
        space_id=people.personal(owner),
        created_by=ctx.user_id,
        domain="launch",
        plan_shape="effort",
        title=title,
        deadline=ctx.now() + timedelta(days=10),
        priority="medium",
        importance="normal",
        priority_score=50,
        status=GoalStatus.PLANNED,
    )
    people.db.add(goal)
    people.db.flush()
    step = Step(goal_id=goal.id, position=1, title=f"{title}: first step", size="small", est_minutes=120)
    people.db.add(step)
    people.db.flush()
    tomorrow = datetime.combine(ctx.now().date() + timedelta(days=1), time(15), ctx.tz)
    future = WorkSession(
        step_id=step.id, user_id=ctx.user_id, starts_at=tomorrow, ends_at=tomorrow + timedelta(hours=1)
    )
    yesterday = tomorrow - timedelta(days=2)
    past = WorkSession(
        step_id=step.id,
        user_id=ctx.user_id,
        starts_at=yesterday,
        ends_at=yesterday + timedelta(hours=1),
        status=WorkSessionStatus.DONE,
        actual_minutes=60,
    )
    people.db.add_all([future, past])
    people.db.flush()
    return goal, step, future, past


def _sessions(db: Session, step_id: uuid.UUID) -> dict[uuid.UUID, uuid.UUID]:
    """session id -> user id, for the sessions the current user can see on that step."""
    return dict(
        db.execute(select(WorkSession.id, WorkSession.user_id).where(WorkSession.step_id == step_id)).all()
    )


def _goal_space(db: Session, goal_id: uuid.UUID) -> uuid.UUID | None:
    return db.execute(select(Goal.space_id).where(Goal.id == goal_id)).scalar_one_or_none()


def test_non_owners_cannot_delete_the_team_or_unshare_a_goal(db, people):
    team_id = _team(people, {"bob": "member", "carol": "lead"})
    goal, *_ = _goal(people, "alice", "Ship v1")
    team_service.share_goal(people.as_("alice"), team_id, goal.id)

    for name in ("bob", "carol"):  # a member and a lead
        ctx = people.as_(name)
        with pytest.raises(ForbiddenError):
            team_service.delete_team(ctx, team_id)
        with pytest.raises(ForbiddenError):
            team_service.unshare_goal(ctx, team_id, goal.id)
        # Straight to the database functions: they check the role themselves.
        for sql, params in (
            ("SELECT app_delete_team(:x)", {"x": team_id}),
            ("SELECT app_unshare_goal(:x)", {"x": goal.id}),
        ):
            with pytest.raises(DBAPIError) as refused, db.begin_nested():
                db.execute(text(sql), params)
            assert getattr(refused.value.orig, "sqlstate", None) == "42501"
        # The `spaces` policy (0006): a member can't delete the team row or take it over.
        with db.begin_nested():
            assert db.execute(text("DELETE FROM spaces WHERE id = :s"), {"s": team_id}).rowcount == 0
            taken = db.execute(
                text("UPDATE spaces SET owner_id = :me WHERE id = :s"), {"me": ctx.user_id, "s": team_id}
            ).rowcount
            assert taken == 0
        with pytest.raises(DBAPIError), db.begin_nested():
            db.execute(text("SELECT app_return_goal_internal(:g)"), {"g": goal.id})  # not callable by the app

    alice = people.as_("alice")
    assert team_service.get_team(alice, team_id).goals[0].id == goal.id  # nothing changed
    assert _goal_space(db, goal.id) == team_id


def test_deleting_a_team_never_deletes_anyones_goals_or_sessions(db, people):
    team_id = _team(people, {"bob": "member"})
    alice_own, alice_own_step, *_ = _goal(people, "alice", "Alice personal")
    bob_own, bob_own_step, *_ = _goal(people, "bob", "Bob personal")
    shared, shared_step, future, past = _goal(people, "bob", "Bob shared")
    team_service.share_goal(people.as_("bob"), team_id, shared.id)
    # The owner gives Bob's step to herself: Bob's future session moves to Alice's calendar.
    assert (
        team_service.assign_step(
            people.as_("alice"), team_id, shared_step.id, people.ids["alice"]
        ).moved_sessions
        == 1
    )
    for name in ("alice", "bob"):
        ctx = people.as_(name)
        start = datetime.combine(ctx.now().date() + timedelta(days=2), time(9), ctx.tz)
        calendar_service.add_event(
            ctx,
            EventCreate(
                title=f"{name} team event",
                starts_at=start,
                ends_at=start + timedelta(hours=1),
                space_id=team_id,
            ),
        )

    bob = people.as_("bob")
    bob_before = {s: _sessions(db, s) for s in (bob_own_step.id, shared_step.id)}
    alice = people.as_("alice")
    alice_before = _sessions(db, alice_own_step.id)

    out = team_service.delete_team(alice, team_id)
    assert out.moved_sessions == 1  # the future session went back to the goal's creator, Bob

    # Alice: her personal goal and its sessions are untouched; the team is gone; her event came home.
    alice = people.as_("alice")
    assert _goal_space(db, alice_own.id) == people.personal("alice")
    assert _sessions(db, alice_own_step.id) == alice_before
    assert team_id not in [t.id for t in team_service.list_teams(alice)]
    with pytest.raises(NotFoundError):
        team_service.get_team(alice, team_id)
    assert _goal_space(db, shared.id) is None  # Bob's goal is his again, not hers
    alice_events = db.execute(
        select(Event.title, Event.space_id).where(Event.owner_id == alice.user_id)
    ).all()
    assert ("alice team event", people.personal("alice")) in alice_events

    # Bob: both goals, every step and every session still exist; the shared one is back in his space.
    bob = people.as_("bob")
    assert _goal_space(db, bob_own.id) == people.personal("bob")
    assert _goal_space(db, shared.id) == people.personal("bob")
    assert (
        db.execute(select(func.count()).select_from(Step).where(Step.goal_id == shared.id)).scalar_one() == 1
    )
    assert db.execute(select(Step.assignee_id).where(Step.id == shared_step.id)).scalar_one() is None
    assert _sessions(db, bob_own_step.id) == bob_before[bob_own_step.id]
    after = _sessions(db, shared_step.id)
    assert set(after) == set(bob_before[shared_step.id]) == {future.id, past.id}  # nothing deleted
    assert after[future.id] == bob.user_id and after[past.id] == bob.user_id
    bob_events = db.execute(select(Event.title, Event.space_id).where(Event.owner_id == bob.user_id)).all()
    assert ("bob team event", people.personal("bob")) in bob_events
    assert db.execute(text("SELECT count(*) FROM spaces WHERE id = :s"), {"s": team_id}).scalar_one() == 0


def test_unsharing_keeps_the_goal_its_steps_and_sessions(db, people):
    team_id = _team(people, {"bob": "member"})
    goal, step, future, past = _goal(people, "bob", "Bob shared")
    team_service.share_goal(people.as_("bob"), team_id, goal.id)
    team_service.assign_step(people.as_("alice"), team_id, step.id, people.ids["alice"])  # future -> Alice

    out = team_service.unshare_goal(people.as_("alice"), team_id, goal.id)
    assert out.moved_sessions == 1
    assert team_service.get_team(people.as_("alice"), team_id).goals == []

    people.as_("bob")
    assert _goal_space(db, goal.id) == people.personal("bob")
    assert db.execute(select(Step.assignee_id).where(Step.id == step.id)).scalar_one() is None
    sessions = _sessions(db, step.id)
    assert set(sessions) == {future.id, past.id} and set(sessions.values()) == {people.ids["bob"]}


def test_leaving_takes_your_goals_back_and_hands_your_steps_back(db, people):
    team_id = _team(people, {"bob": "member"})
    bobs, bobs_step, *_ = _goal(people, "bob", "Bob shared")
    alices, alices_step, alices_future, _ = _goal(people, "alice", "Alice shared")
    team_service.share_goal(people.as_("bob"), team_id, bobs.id)
    team_service.share_goal(people.as_("alice"), team_id, alices.id)
    team_service.assign_step(people.as_("bob"), team_id, alices_step.id, people.ids["bob"])  # Bob takes it

    with pytest.raises(ForbiddenError):  # the owner can't leave (she deletes the team instead)
        team_service.remove_member(people.as_("alice"), team_id, people.ids["alice"])

    team_service.remove_member(people.as_("bob"), team_id, people.ids["bob"])  # Bob leaves

    bob = people.as_("bob")
    assert team_id not in [t.id for t in team_service.list_teams(bob)]
    assert _goal_space(db, bobs.id) == people.personal("bob")  # his goal came with him
    assert _goal_space(db, alices.id) is None  # he no longer sees the team's goal

    alice = people.as_("alice")
    detail = team_service.get_team(alice, team_id)
    assert [g.id for g in detail.goals] == [alices.id]
    assert detail.goals[0].steps[0].assignee_id is None
    assert _sessions(db, alices_step.id)[alices_future.id] == alice.user_id  # the session came back to her
