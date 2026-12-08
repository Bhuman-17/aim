"""
"Delete my account" on a real database (needs migration 0008): it removes the signed-in user and
ONLY their own data.

Proves, with four people (Alice deletes her account; Bob, Carol and Dave must not lose anything):
  * every row that belongs to someone else survives: their users, personal spaces, goals, steps,
    sessions, events, notes, chat threads and preferences (compared by id, as the database owner,
    before and after);
  * a team Alice OWNED is deleted like "Delete team": Bob's goal shared there goes back to Bob's
    personal space with its steps, his team event and his notes go back to his personal space, and
    Alice's future session on Bob's goal goes back to Bob;
  * a team Alice was IN is left like "Leave team": the team, its owner (Carol) and Bob stay; Alice's
    step on Carol's goal is unassigned; Alice's goal shared there is gone with her;
  * nothing of Alice's is left: user, personal space, preferences, memberships, goals, sessions
    (including a past one on Bob's goal: her record), events, notes, invitations she sent, threads;
  * the function only ever acts on the caller: without a signed-in user it refuses, and it takes no
    user id, so nobody can name somebody else;
  * the route refuses without the typed confirmation, before anything is deleted.

One transaction per test, rolled back at the end. Skipped when no database is configured, or when the
database is not at this code's newest migration (tests/integration/db_target.py).
"""

from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app import main
from app.api.deps import get_user_context
from app.core.config import Settings
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.models.goal import Goal, GoalStatus
from app.models.step import Step
from app.models.work_session import WorkSession, WorkSessionStatus
from app.repositories import user_repository
from app.schemas.me_schemas import AccountDeleteIn
from app.schemas.team_schemas import InviteCreate, InviteRole
from app.services import me_service, team_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)

NAMES = ("alice", "bob", "carol", "dave")


class FakeMailer:
    def send(self, to: str, subject: str, body: str) -> None:
        pass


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


class People:
    def __init__(self, db: Session) -> None:
        self.db = db
        tag = uuid.uuid4().hex[:8]
        self.ids = {
            n: get_or_create_user_id(db, f"test|{n}-{tag}", f"{n}-{tag}@example.com", n.title())
            for n in NAMES
        }
        self.emails = {n: f"{n}-{tag}@example.com" for n in NAMES}
        for n in NAMES:
            prefs = user_repository.get_preferences(db, self.ids[n])
            if prefs is not None:
                prefs.day_start, prefs.day_end, prefs.work_weekdays = time(8, 0), time(20, 0), list(range(7))
        db.flush()
        self.personal = {n: self._personal(n) for n in NAMES}

    def as_(self, name: str) -> UserContext:
        set_current_user(self.db, self.ids[name])
        return UserContext(db=self.db, user_id=self.ids[name])

    def _personal(self, name: str) -> uuid.UUID:
        space = user_repository.get_personal_space(self.db, self.as_(name).user_id)
        assert space is not None
        return space.id


@pytest.fixture()
def people(db):
    return People(db)


def _team(people: People, owner: str, name: str, members: dict[str, InviteRole]) -> uuid.UUID:
    team = team_service.create_team(people.as_(owner), name)
    for member, role in members.items():
        out = team_service.invite(
            people.as_(owner), team.id, InviteCreate(email=people.emails[member], role=role), FakeMailer()
        )
        assert out.link
        team_service.accept_invite(people.as_(member), out.link.rsplit("/", 1)[1])
    return team.id


def _goal(people: People, owner: str, title: str) -> tuple[uuid.UUID, uuid.UUID]:
    """A planned goal in the owner's personal space with one step and one future session. (goal, step)"""
    ctx = people.as_(owner)
    goal = Goal(
        space_id=people.personal[owner],
        created_by=ctx.user_id,
        domain="test",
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
    step = Step(goal_id=goal.id, position=1, title=f"{title}: step", size="small", est_minutes=120)
    people.db.add(step)
    people.db.flush()
    start = datetime.combine(ctx.now().date() + timedelta(days=1), time(15), ctx.tz)
    people.db.add(
        WorkSession(step_id=step.id, user_id=ctx.user_id, starts_at=start, ends_at=start + timedelta(hours=1))
    )
    people.db.flush()
    return goal.id, step.id


def _event(people: People, owner: str, space: uuid.UUID, title: str) -> None:
    ctx = people.as_(owner)
    start = datetime.combine(ctx.now().date() + timedelta(days=2), time(10), ctx.tz)
    people.db.execute(
        text(
            "INSERT INTO events (space_id, owner_id, title, starts_at, ends_at) VALUES (:s, :o, :t, :a, :b)"
        ),
        {"s": space, "o": ctx.user_id, "t": title, "a": start, "b": start + timedelta(hours=1)},
    )


def _note(people: People, owner: str, space: uuid.UUID, title: str) -> None:
    ctx = people.as_(owner)
    people.db.execute(
        text(
            "INSERT INTO documents (space_id, owner_id, title, filename, page_count, size_bytes) "
            "VALUES (:s, :o, :t, 'n.pdf', 1, 10)"
        ),
        {"s": space, "o": ctx.user_id, "t": title},
    )


def _thread(people: People, owner: str) -> None:
    ctx = people.as_(owner)
    people.db.execute(
        text("INSERT INTO checkpoints (thread_id, checkpoint_id, checkpoint) VALUES (:t, '1', '{}'::jsonb)"),
        {"t": f"{ctx.user_id}:{uuid.uuid4()}"},
    )


TABLE_ROWS = {
    # table -> SQL returning (id, whose) for every row; "whose" is the user the row belongs to.
    "users": "SELECT id::text, id::text FROM users",
    "spaces": "SELECT id::text, owner_id::text FROM spaces WHERE kind = 'personal'",
    "preferences": "SELECT user_id::text, user_id::text FROM preferences",
    "goals": "SELECT id::text, created_by::text FROM goals",
    "steps": "SELECT s.id::text, g.created_by::text FROM steps s JOIN goals g ON g.id = s.goal_id",
    "events": "SELECT id::text, owner_id::text FROM events",
    "documents": "SELECT id::text, owner_id::text FROM documents",
    "checkpoints": "SELECT thread_id, split_part(thread_id, ':', 1) FROM checkpoints",
}


def _rows_of_others(db: Session, ids: set[str], gone: str) -> dict[str, set[str]]:
    """As the database owner (RLS off): every row of the test people except `gone`'s, per table."""
    db.execute(text("RESET ROLE"))
    try:
        return {
            table: {row_id for row_id, whose in db.execute(text(sql)).all() if whose in ids and whose != gone}
            for table, sql in TABLE_ROWS.items()
        }
    finally:
        db.execute(text("SET LOCAL ROLE pilot_app"))


def _left_of(db: Session, user: str) -> dict[str, int]:
    """As the database owner: how many rows still belong to `user`, per table."""
    checks = {
        "users": "SELECT count(*) FROM users WHERE id = :u",
        "spaces": "SELECT count(*) FROM spaces WHERE owner_id = :u",
        "memberships": "SELECT count(*) FROM memberships WHERE user_id = :u",
        "preferences": "SELECT count(*) FROM preferences WHERE user_id = :u",
        "goals": "SELECT count(*) FROM goals WHERE created_by = :u",
        "work_sessions": "SELECT count(*) FROM work_sessions WHERE user_id = :u",
        "steps assigned": "SELECT count(*) FROM steps WHERE assignee_id = :u",
        "events": "SELECT count(*) FROM events WHERE owner_id = :u",
        "documents": "SELECT count(*) FROM documents WHERE owner_id = :u",
        "plan_changes": "SELECT count(*) FROM plan_changes WHERE requested_by = :u",
        "invitations": "SELECT count(*) FROM invitations WHERE invited_by = :u OR accepted_by = :u",
        "checkpoints": "SELECT count(*) FROM checkpoints "
        "WHERE split_part(thread_id, ':', 1) = CAST(:u AS text)",
    }
    db.execute(text("RESET ROLE"))
    try:
        return {name: int(db.execute(text(sql), {"u": user}).scalar_one()) for name, sql in checks.items()}
    finally:
        db.execute(text("SET LOCAL ROLE pilot_app"))


def _as_owner(db: Session, sql: str, **params: object) -> list[tuple]:
    db.execute(text("RESET ROLE"))
    try:
        return [tuple(r) for r in db.execute(text(sql), params).all()]
    finally:
        db.execute(text("SET LOCAL ROLE pilot_app"))


def test_deleting_my_account_removes_only_my_data(db, people):
    alice = str(people.ids["alice"])
    team_a = _team(people, "alice", "Alice's team", {"bob": "member", "carol": "lead"})
    team_c = _team(people, "carol", "Carol's team", {"alice": "member", "bob": "member"})

    # Alice: a personal goal, goals shared in both teams, events, a note, a chat thread.
    _goal(people, "alice", "Alice private")
    alice_in_a, _ = _goal(people, "alice", "Alice in A")
    alice_in_c, _ = _goal(people, "alice", "Alice in C")
    team_service.share_goal(people.as_("alice"), team_a, alice_in_a)
    team_service.share_goal(people.as_("alice"), team_c, alice_in_c)
    _event(people, "alice", people.personal["alice"], "Alice dentist")
    _note(people, "alice", people.personal["alice"], "Alice notes")
    _thread(people, "alice")

    # Bob shares a goal in Alice's team; Alice takes its step (her future session) and did a past one.
    bob_goal, bob_step = _goal(people, "bob", "Bob in A")
    team_service.share_goal(people.as_("bob"), team_a, bob_goal)
    team_service.assign_step(people.as_("alice"), team_a, bob_step, people.ids["alice"])
    ctx = people.as_("alice")
    past = datetime.combine(ctx.now().date() - timedelta(days=1), time(9), ctx.tz)
    db.add(
        WorkSession(
            step_id=bob_step,
            user_id=ctx.user_id,
            starts_at=past,
            ends_at=past + timedelta(hours=1),
            status=WorkSessionStatus.DONE,
            actual_minutes=60,
        )
    )
    db.flush()
    _event(people, "bob", team_a, "Bob team standup")
    _note(people, "bob", team_a, "Bob team notes")
    _thread(people, "bob")

    # Carol shares a goal in her team and gives its step to Alice. Dave is unrelated.
    carol_goal, carol_step = _goal(people, "carol", "Carol in C")
    team_service.share_goal(people.as_("carol"), team_c, carol_goal)
    team_service.assign_step(people.as_("carol"), team_c, carol_step, people.ids["alice"])
    _goal(people, "dave", "Dave private")
    _event(people, "dave", people.personal["dave"], "Dave gym")
    _thread(people, "dave")

    ids = {str(i) for i in people.ids.values()}
    before = _rows_of_others(db, ids, gone=alice)

    out = me_service.delete_account(people.as_("alice"), AccountDeleteIn(confirm="DELETE"))
    assert (out.teams_deleted, out.teams_left) == (1, 1)

    # 1. Nobody else lost a single row (some moved: checked below).
    after = _rows_of_others(db, ids, gone=alice)
    for table in TABLE_ROWS:
        assert before[table] <= after[table], f"{table}: another user's rows were deleted"

    # 2. Nothing of Alice's is left anywhere.
    assert _left_of(db, alice) == dict.fromkeys(_left_of(db, alice), 0)

    # 3. Alice's team was deleted like "Delete team": Bob's things are back in his personal space,
    #    and his goal's future session (Alice's) went back to him.
    assert _as_owner(db, "SELECT count(*) FROM spaces WHERE id = :s", s=team_a) == [(0,)]
    bob_personal = people.personal["bob"]
    assert _as_owner(db, "SELECT space_id FROM goals WHERE id = :g", g=bob_goal) == [(bob_personal,)]
    assert _as_owner(
        db,
        "SELECT space_id FROM events WHERE title = 'Bob team standup' AND owner_id = :b",
        b=people.ids["bob"],
    ) == [(bob_personal,)]
    assert _as_owner(
        db,
        "SELECT space_id FROM documents WHERE title = 'Bob team notes' AND owner_id = :b",
        b=people.ids["bob"],
    ) == [(bob_personal,)]
    sessions = _as_owner(db, "SELECT user_id, status FROM work_sessions WHERE step_id = :s", s=bob_step)
    assert sessions == [(people.ids["bob"], "planned")]  # Alice's past one went with her

    # 4. Carol's team was only left: it, Carol and Bob stay; Carol's step is free again.
    assert _as_owner(
        db, "SELECT user_id, role FROM memberships WHERE space_id = :s ORDER BY role", s=team_c
    ) == [
        (people.ids["bob"], "member"),
        (people.ids["carol"], "owner"),
    ]
    assert _as_owner(
        db,
        "SELECT space_id, assignee_id FROM goals g JOIN steps s ON s.goal_id = g.id WHERE g.id = :g",
        g=carol_goal,
    ) == [(team_c, None)]
    assert _as_owner(db, "SELECT count(*) FROM goals WHERE id IN (:a, :c)", a=alice_in_a, c=alice_in_c) == [
        (0,)
    ]


def test_the_function_only_acts_on_the_signed_in_user(db, people):
    people.as_("alice")
    db.execute(text("SELECT set_config('app.user_id', '', true)"))  # nobody signed in
    with pytest.raises(DBAPIError) as refused, db.begin_nested():
        db.execute(text("SELECT app_delete_my_account()"))
    assert getattr(refused.value.orig, "sqlstate", None) == "42501"
    # No way to name someone else: the function takes no arguments.
    with pytest.raises(DBAPIError), db.begin_nested():
        db.execute(text("SELECT app_delete_my_account(:u)"), {"u": people.ids["bob"]})
    assert all(_left_of(db, str(people.ids[n]))["users"] == 1 for n in NAMES)


def test_route_needs_the_typed_confirmation(db, people, monkeypatch):
    settings = Settings(_env_file=None)  # type: ignore[call-arg]  # development defaults, no Sentry
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    app = main.create_app()
    app.dependency_overrides[get_user_context] = lambda: people.as_("dave")
    client = TestClient(app)
    for body in ({}, {"confirm": "delete"}, {"confirm": "yes"}):
        assert client.post("/api/v1/me/delete-account", json=body).status_code == 422
    assert _left_of(db, str(people.ids["dave"]))["users"] == 1
    response = client.post("/api/v1/me/delete-account", json={"confirm": "DELETE"})
    assert response.status_code == 200 and response.json() == {"teams_deleted": 0, "teams_left": 0}
    assert _left_of(db, str(people.ids["dave"]))["users"] == 0
