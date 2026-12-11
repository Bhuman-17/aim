"""
Team management on a real database (needs migration 0007): delete a team, unshare a goal, leave.

Proves:
  * non-owners (member, lead) can't delete the team or unshare a goal: neither through the service
    nor by calling the database functions directly, and the `spaces` policy no longer lets a member
    delete the team row or make themselves its owner;
  * deleting a team never deletes anyone's goal, steps or sessions: acting as each goal's creator,
    the goal still exists in their PERSONAL space (not a team space) with the same steps and
    sessions as before, and the other members can no longer see it; team events go back to the
    people who added them;
  * unsharing keeps the goal, its steps and its sessions; the person who shared a goal may unshare
    it too (0007), but a lead or member who didn't share it still may not;
  * leaving takes your shared goals back with you (same checks as above) and hands your steps on
    the team's other goals back to their creators; the owner can't leave;
  * the three routes (DELETE /teams/{id}, DELETE /teams/{id}/goals/{goal}, DELETE
    /teams/{id}/members/{user}) answer correctly against the real functions.

The service clears SQLAlchemy's identity map after every database function (`_definer`), because
the function moves rows behind the ORM's back. So these tests keep PLAIN ids (the `Plan` below),
never ORM objects, across those calls: touching an expired object whose row the current user can no
longer see makes SQLAlchemy raise ObjectDeletedError instead of answering.

One transaction per test, rolled back at the end (the route tests reuse that same transaction in
place of the per-request session); a fake mailer (no email is sent).
Skipped when no database is configured, or when the database is not at this code's newest
migration (tests/integration/db_target.py).
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app import main
from app.api.deps import get_user_context
from app.core.config import Settings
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
pytestmark = [pytest.mark.skipif(not DB_URL, reason=SKIP_REASON), pytest.mark.usefixtures("teams_enabled")]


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
        self.db.flush()
        # Plain ids, read once now: safe to use after any call that clears the ORM cache.
        self.personal_ids = {name: self._personal(name) for name in self.ids}

    def as_(self, name: str) -> UserContext:
        set_current_user(self.db, self.ids[name])
        return UserContext(db=self.db, user_id=self.ids[name])

    def _personal(self, name: str) -> uuid.UUID:
        space = user_repository.get_personal_space(self.db, self.as_(name).user_id)
        assert space is not None
        return space.id

    def personal(self, name: str) -> uuid.UUID:
        return self.personal_ids[name]


@pytest.fixture()
def people(db):
    return People(db)


@dataclass(frozen=True)
class Plan:
    """A goal with one step, a future planned session and a past done session, as plain ids."""

    goal: uuid.UUID
    step: uuid.UUID
    future: uuid.UUID
    past: uuid.UUID


@dataclass(frozen=True)
class Seen:
    """What one user can see of one goal: its space (and that space's kind), steps and sessions."""

    space: uuid.UUID | None
    kind: str | None
    steps: frozenset[uuid.UUID]
    sessions: dict[uuid.UUID, uuid.UUID]  # session id -> whose calendar it is in


def _team(people: People, members: dict[str, InviteRole]) -> uuid.UUID:
    """Alice's team with the given members ({"bob": "member", "carol": "lead"})."""
    team = team_service.create_team(people.as_("alice"), "Launch crew")
    for name, role in members.items():
        invite = InviteCreate(email=people.emails[name], role=role)
        out = team_service.invite(people.as_("alice"), team.id, invite, FakeMailer())
        assert out.link
        team_service.accept_invite(people.as_(name), out.link.rsplit("/", 1)[1])
    return team.id


def _goal(people: People, owner: str, title: str) -> Plan:
    """A planned goal in the owner's personal space: one step, a future planned session and a past
    done session, both the owner's. Returns plain ids only."""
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
    return Plan(goal=goal.id, step=step.id, future=future.id, past=past.id)


def _seen(people: People, name: str, goal_id: uuid.UUID) -> Seen:
    """Acting as `name`: the goal's space and its kind, its steps and its sessions (plain SQL, no ORM
    objects, so nothing can be stale)."""
    db = people.db
    people.as_(name)
    row = db.execute(
        text(
            "SELECT g.space_id, s.kind FROM goals g LEFT JOIN spaces s ON s.id = g.space_id WHERE g.id = :g"
        ),
        {"g": goal_id},
    ).one_or_none()
    steps = frozenset(db.execute(select(Step.id).where(Step.goal_id == goal_id)).scalars())
    sessions = dict(
        db.execute(
            select(WorkSession.id, WorkSession.user_id)
            .join(Step, Step.id == WorkSession.step_id)
            .where(Step.goal_id == goal_id)
        ).all()
    )
    return Seen(space=row[0] if row else None, kind=row[1] if row else None, steps=steps, sessions=sessions)


def _assert_back_with_creator(people: People, creator: str, goal_id: uuid.UUID, before: Seen) -> Seen:
    """As the creator: the goal exists, in their personal space (no team space), with the same steps
    and the same sessions as before (none deleted, none added). Returns what they see now."""
    now = _seen(people, creator, goal_id)
    assert now.space == people.personal(creator), "the goal must be back in its creator's personal space"
    assert now.kind == "personal"
    assert now.steps == before.steps and len(now.steps) > 0
    assert set(now.sessions) == set(before.sessions) and len(now.sessions) > 0
    return now


def _assert_invisible_to(people: People, names: tuple[str, ...], goal_id: uuid.UUID) -> None:
    """The other members can't see the goal, its steps or its sessions any more."""
    for name in names:
        nothing = Seen(space=None, kind=None, steps=frozenset(), sessions={})
        assert _seen(people, name, goal_id) == nothing, name


def test_non_owners_cannot_delete_the_team_or_unshare_a_goal(db, people):
    team_id = _team(people, {"bob": "member", "carol": "lead"})
    plan = _goal(people, "alice", "Ship v1")
    team_service.share_goal(people.as_("alice"), team_id, plan.goal)

    for name in ("bob", "carol"):  # a member and a lead
        ctx = people.as_(name)
        with pytest.raises(ForbiddenError):
            team_service.delete_team(ctx, team_id)
        with pytest.raises(ForbiddenError):
            team_service.unshare_goal(ctx, team_id, plan.goal)
        # Straight to the database functions: they check the role themselves.
        for sql, params in (
            ("SELECT app_delete_team(:x)", {"x": team_id}),
            ("SELECT app_unshare_goal(:x)", {"x": plan.goal}),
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
            # not callable by the app
            db.execute(text("SELECT app_return_goal_internal(:g)"), {"g": plan.goal})

    alice = people.as_("alice")
    assert team_service.get_team(alice, team_id).goals[0].id == plan.goal  # nothing changed
    assert _seen(people, "alice", plan.goal).space == team_id


def test_deleting_a_team_never_deletes_anyones_goals_or_sessions(db, people):
    team_id = _team(people, {"bob": "member"})
    alice_own = _goal(people, "alice", "Alice personal")
    bob_own = _goal(people, "bob", "Bob personal")
    shared = _goal(people, "bob", "Bob shared")
    team_service.share_goal(people.as_("bob"), team_id, shared.goal)
    # The owner gives Bob's step to herself: Bob's future session moves to Alice's calendar.
    given = team_service.assign_step(people.as_("alice"), team_id, shared.step, people.ids["alice"])
    assert given.moved_sessions == 1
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

    # Before, as each goal's creator (the shared goal is still in the team space: Alice sees it too).
    before = {
        "alice_own": _seen(people, "alice", alice_own.goal),
        "bob_own": _seen(people, "bob", bob_own.goal),
        "shared": _seen(people, "bob", shared.goal),
    }
    assert before["shared"].space == team_id and before["shared"].kind == "team"
    assert before["shared"].sessions == {shared.future: people.ids["alice"], shared.past: people.ids["bob"]}
    assert _seen(people, "alice", shared.goal).space == team_id

    out = team_service.delete_team(people.as_("alice"), team_id)
    assert out.team_id == team_id
    assert out.moved_sessions == 1  # the future session went back to the goal's creator, Bob

    # Every goal is with its creator, in a personal space, with the same steps and sessions.
    _assert_back_with_creator(people, "alice", alice_own.goal, before["alice_own"])
    _assert_back_with_creator(people, "bob", bob_own.goal, before["bob_own"])
    assert _seen(people, "alice", alice_own.goal).sessions == before["alice_own"].sessions
    assert _seen(people, "bob", bob_own.goal).sessions == before["bob_own"].sessions
    shared_now = _assert_back_with_creator(people, "bob", shared.goal, before["shared"])
    assert shared_now.sessions == {shared.future: people.ids["bob"], shared.past: people.ids["bob"]}
    people.as_("bob")
    assert db.execute(select(Step.assignee_id).where(Step.id == shared.step)).scalar_one() is None
    # ... and nobody else can see Bob's goal any more; Alice's own goal stays hers alone.
    _assert_invisible_to(people, ("alice", "carol"), shared.goal)
    _assert_invisible_to(people, ("bob",), alice_own.goal)

    # The team is gone; each team event is back in its owner's personal space.
    alice = people.as_("alice")
    assert team_id not in [t.id for t in team_service.list_teams(alice)]
    with pytest.raises(NotFoundError):
        team_service.get_team(alice, team_id)
    for name in ("alice", "bob"):
        people.as_(name)
        mine = select(Event.title, Event.space_id).where(Event.owner_id == people.ids[name])
        events = db.execute(mine).all()
        assert (f"{name} team event", people.personal(name)) in events
    assert db.execute(text("SELECT count(*) FROM spaces WHERE id = :s"), {"s": team_id}).scalar_one() == 0


def test_unsharing_keeps_the_goal_its_steps_and_sessions(db, people):
    team_id = _team(people, {"bob": "member"})
    plan = _goal(people, "bob", "Bob shared")
    team_service.share_goal(people.as_("bob"), team_id, plan.goal)
    team_service.assign_step(people.as_("alice"), team_id, plan.step, people.ids["alice"])  # future -> Alice
    before = _seen(people, "bob", plan.goal)

    out = team_service.unshare_goal(people.as_("alice"), team_id, plan.goal)
    assert out.goal_id == plan.goal and out.moved_sessions == 1
    assert team_service.get_team(people.as_("alice"), team_id).goals == []

    now = _assert_back_with_creator(people, "bob", plan.goal, before)
    assert set(now.sessions.values()) == {people.ids["bob"]}
    people.as_("bob")
    assert db.execute(select(Step.assignee_id).where(Step.id == plan.step)).scalar_one() is None
    _assert_invisible_to(people, ("alice",), plan.goal)


def test_the_sharer_can_unshare_their_goal_but_others_cannot(db, people):
    team_id = _team(people, {"bob": "member", "carol": "lead"})
    plan = _goal(people, "bob", "Bob shared")
    team_service.share_goal(people.as_("bob"), team_id, plan.goal)
    before = _seen(people, "bob", plan.goal)

    # Carol (a lead) didn't share it: refused by the service and by the database function itself.
    with pytest.raises(ForbiddenError):
        team_service.unshare_goal(people.as_("carol"), team_id, plan.goal)
    people.as_("carol")
    with pytest.raises(DBAPIError) as refused, db.begin_nested():
        db.execute(text("SELECT app_unshare_goal(:x)"), {"x": plan.goal})
    assert getattr(refused.value.orig, "sqlstate", None) == "42501"

    out = team_service.unshare_goal(people.as_("bob"), team_id, plan.goal)  # Bob, a member, shared it
    assert out.goal_id == plan.goal
    _assert_back_with_creator(people, "bob", plan.goal, before)
    _assert_invisible_to(people, ("alice", "carol"), plan.goal)


def test_leaving_takes_your_goals_back_and_hands_your_steps_back(db, people):
    team_id = _team(people, {"bob": "member"})
    bobs = _goal(people, "bob", "Bob shared")
    alices = _goal(people, "alice", "Alice shared")
    team_service.share_goal(people.as_("bob"), team_id, bobs.goal)
    team_service.share_goal(people.as_("alice"), team_id, alices.goal)
    team_service.assign_step(people.as_("bob"), team_id, alices.step, people.ids["bob"])  # Bob takes it
    bobs_before = _seen(people, "bob", bobs.goal)
    alices_before = _seen(people, "alice", alices.goal)

    with pytest.raises(ForbiddenError):  # the owner can't leave (she deletes the team instead)
        team_service.remove_member(people.as_("alice"), team_id, people.ids["alice"])

    team_service.remove_member(people.as_("bob"), team_id, people.ids["bob"])  # Bob leaves

    # Bob's goal came with him, whole; Alice (still in the team) no longer sees it.
    assert team_id not in [t.id for t in team_service.list_teams(people.as_("bob"))]
    _assert_back_with_creator(people, "bob", bobs.goal, bobs_before)
    _assert_invisible_to(people, ("alice", "carol"), bobs.goal)

    # Alice's goal stays in the team, whole; Bob no longer sees it; his step and session came back to her.
    alices_now = _seen(people, "alice", alices.goal)
    assert alices_now.space == team_id and alices_now.kind == "team"
    assert alices_now.steps == alices_before.steps
    assert set(alices_now.sessions) == set(alices_before.sessions)
    assert alices_now.sessions[alices.future] == people.ids["alice"]
    _assert_invisible_to(people, ("bob",), alices.goal)
    detail = team_service.get_team(people.as_("alice"), team_id)
    assert [g.id for g in detail.goals] == [alices.goal]
    assert detail.goals[0].steps[0].assignee_id is None


# ----- the routes, against the real database functions -----------------------------------------


class Api:
    """The real app with the per-request session replaced by this test's transaction (so nothing is
    committed), acting as whichever test user `call` names."""

    def __init__(self, people: People, monkeypatch: pytest.MonkeyPatch) -> None:
        settings = Settings(_env_file=None)  # type: ignore[call-arg]  # development defaults, no Sentry
        monkeypatch.setattr(main, "get_settings", lambda: settings)
        self.app = main.create_app()
        self.client = TestClient(self.app)
        self.people = people

    def call(self, name: str, method: str, path: str):
        def as_user() -> Iterator[UserContext]:
            yield self.people.as_(name)

        self.app.dependency_overrides[get_user_context] = as_user
        return self.client.request(method, f"/api/v1{path}")


@pytest.fixture()
def api(people, monkeypatch):
    return Api(people, monkeypatch)


def test_route_delete_team(db, people, api):
    team_id = _team(people, {"bob": "member"})
    plan = _goal(people, "bob", "Bob shared")
    team_service.share_goal(people.as_("bob"), team_id, plan.goal)
    team_service.assign_step(people.as_("alice"), team_id, plan.step, people.ids["alice"])
    before = _seen(people, "bob", plan.goal)

    assert api.call("bob", "DELETE", f"/teams/{team_id}").status_code == 403  # a member can't
    answer = api.call("alice", "DELETE", f"/teams/{team_id}")
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"team_id": str(team_id), "moved_sessions": 1}
    assert api.call("alice", "GET", f"/teams/{team_id}").status_code == 404

    _assert_back_with_creator(people, "bob", plan.goal, before)
    _assert_invisible_to(people, ("alice",), plan.goal)


def test_route_unshare_goal(db, people, api):
    team_id = _team(people, {"bob": "member", "carol": "lead"})
    plan = _goal(people, "bob", "Bob shared")
    team_service.share_goal(people.as_("bob"), team_id, plan.goal)
    before = _seen(people, "bob", plan.goal)

    path = f"/teams/{team_id}/goals/{plan.goal}"
    assert api.call("carol", "DELETE", path).status_code == 403  # a lead who didn't share it
    answer = api.call("alice", "DELETE", path)
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"goal_id": str(plan.goal), "moved_sessions": 0}
    assert api.call("alice", "GET", f"/teams/{team_id}").json()["goals"] == []

    _assert_back_with_creator(people, "bob", plan.goal, before)
    _assert_invisible_to(people, ("alice",), plan.goal)


def test_route_leave_team(db, people, api):
    team_id = _team(people, {"bob": "member"})
    plan = _goal(people, "bob", "Bob shared")
    team_service.share_goal(people.as_("bob"), team_id, plan.goal)
    before = _seen(people, "bob", plan.goal)

    assert api.call("alice", "DELETE", f"/teams/{team_id}/members/{people.ids['alice']}").status_code == 403
    answer = api.call("bob", "DELETE", f"/teams/{team_id}/members/{people.ids['bob']}")
    assert answer.status_code == 204, answer.text
    assert api.call("bob", "GET", f"/teams/{team_id}").status_code == 404

    _assert_back_with_creator(people, "bob", plan.goal, before)
    _assert_invisible_to(people, ("alice",), plan.goal)
    members = api.call("alice", "GET", f"/teams/{team_id}").json()["members"]
    assert [m["user_id"] for m in members] == [str(people.ids["alice"])]
