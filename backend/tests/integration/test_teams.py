"""
Teams-lite on a real database (aim-dev), as the `pilot_app` role with row-level security:
invites, roles, shared goals with assigned steps, common free slots, workload, and the privacy
proofs: a teammate NEVER sees another member's personal events (only busy times, no titles),
and a plain member can't add people or promote themselves.

One transaction, rolled back at the end; a fake mailer (no email is sent).
Skipped when no database is configured (tests/integration/db_target.py).
"""

import uuid
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.errors import ForbiddenError, NotFoundError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.models.goal import Goal, GoalStatus
from app.models.step import Step
from app.models.work_session import WorkSession
from app.repositories import team_repository, user_repository
from app.schemas.event_schemas import EventCreate, EventUpdate
from app.schemas.team_schemas import InviteCreate
from app.services import calendar_service, goal_service, team_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)

SECRET_TITLE = "Therapy appointment"


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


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
        for name in self.ids:  # a predictable working day for everyone
            prefs = user_repository.get_preferences(db, self.ids[name])
            if prefs is not None:
                prefs.day_start, prefs.day_end, prefs.work_weekdays = time(8, 0), time(20, 0), list(range(7))

    def as_(self, name: str) -> UserContext:
        set_current_user(self.db, self.ids[name])
        return UserContext(db=self.db, user_id=self.ids[name])


@pytest.fixture()
def people(db):
    return People(db)


def _team_with_bob(people: People) -> tuple[uuid.UUID, FakeMailer]:
    alice = people.as_("alice")
    team = team_service.create_team(alice, "Launch crew")
    mailer = FakeMailer()
    out = team_service.invite(alice, team.id, InviteCreate(email=people.emails["bob"], role="member"), mailer)
    assert out.sent is True and out.link and mailer.sent[0][0] == people.emails["bob"]
    token = out.link.rsplit("/", 1)[1]
    team_service.accept_invite(people.as_("bob"), token)
    return team.id, mailer


def _tomorrow(ctx: UserContext, hour: int) -> datetime:
    return datetime.combine(ctx.now().date() + timedelta(days=1), time(hour), ctx.tz)


def test_invite_by_email_only_the_invited_email_can_join_once(db, people):
    alice = people.as_("alice")
    team = team_service.create_team(alice, "Launch crew")
    mailer = FakeMailer()
    out = team_service.invite(alice, team.id, InviteCreate(email=people.emails["bob"].upper()), mailer)
    token = out.link.rsplit("/", 1)[1]
    assert token in mailer.sent[0][2] and "Launch crew" in mailer.sent[0][1]
    stored = db.execute(text("SELECT token_hash FROM invitations WHERE id = :i"), {"i": out.id}).scalar_one()
    assert stored == team_service.hash_token(token) and token not in stored  # only the hash is kept

    with pytest.raises(ForbiddenError, match="different email"):
        team_service.accept_invite(people.as_("carol"), token)
    joined = team_service.accept_invite(people.as_("bob"), token)
    assert joined.team_id == team.id
    with pytest.raises(NotFoundError):
        team_service.accept_invite(people.as_("bob"), token)  # used once
    with pytest.raises(NotFoundError):
        team_service.accept_invite(people.as_("carol"), "x" * 43)

    detail = team_service.get_team(people.as_("bob"), team.id)
    assert {m.name: m.role for m in detail.members} == {"Alice": "owner", "Bob": "member"}
    assert detail.invitations == []  # members don't see invites


def test_a_failed_email_keeps_the_invite_and_returns_the_link(db, people):
    class Broken:
        def send(self, *_):
            raise OSError("smtp down")

    alice = people.as_("alice")
    team = team_service.create_team(alice, "Crew")
    out = team_service.invite(alice, team.id, InviteCreate(email=people.emails["carol"]), Broken())
    assert out.sent is False and out.link
    assert [i.email for i in team_service.get_team(alice, team.id).invitations] == [people.emails["carol"]]


def test_teammates_never_see_each_others_personal_events(db, people):
    team_id, _ = _team_with_bob(people)
    alice = people.as_("alice")
    start = _tomorrow(alice, 10)
    calendar_service.add_event(
        alice, EventCreate(title=SECRET_TITLE, starts_at=start, ends_at=start + timedelta(hours=1))
    )

    bob = people.as_("bob")
    # 1. Direct SQL as Bob: the row doesn't exist for him.
    assert (
        db.execute(text("SELECT count(*) FROM events WHERE title = :t"), {"t": SECRET_TITLE}).scalar_one()
        == 0
    )
    # 2. His calendar doesn't show it.
    items = calendar_service.list_calendar(bob, start - timedelta(hours=2), start + timedelta(hours=3))
    assert SECRET_TITLE not in [i.title for i in items]
    # 3. The team view gives only WHEN Alice is busy: no title, no id, no space.
    busy = db.execute(
        text("SELECT * FROM app_team_busy(:s, :a, :b)"),
        {"s": team_id, "a": start - timedelta(hours=1), "b": start + timedelta(hours=2)},
    )
    assert set(busy.keys()) == {"user_id", "starts_at", "ends_at", "recurrence", "skipped_starts", "source"}
    rows = busy.all()
    assert any(r.user_id == people.ids["alice"] and r.starts_at == start for r in rows)
    assert SECRET_TITLE not in str(rows)
    # 4. Common free slots leave that hour out.
    slots = team_service.common_free_slots(
        bob, team_id, start - timedelta(hours=2), start + timedelta(hours=3)
    )
    assert slots and not any(s.starts_at < start + timedelta(hours=1) and s.ends_at > start for s in slots)

    # 5. An outsider gets nothing at all.
    people.as_("carol")
    assert (
        db.execute(
            text("SELECT count(*) FROM app_team_busy(:s, :a, :b)"),
            {"s": team_id, "a": start - timedelta(hours=1), "b": start + timedelta(hours=2)},
        ).scalar_one()
        == 0
    )
    assert db.execute(text("SELECT count(*) FROM app_team_members(:s)"), {"s": team_id}).scalar_one() == 0
    with pytest.raises(NotFoundError):
        team_service.get_team(people.as_("carol"), team_id)


def test_a_member_cannot_add_people_or_promote_themselves(db, people):
    team_id, _ = _team_with_bob(people)
    people.as_("bob")
    with pytest.raises(DBAPIError), db.begin_nested():
        db.execute(
            text("INSERT INTO memberships (space_id, user_id, role) VALUES (:s, :u, 'member')"),
            {"s": team_id, "u": people.ids["carol"]},
        )
    with db.begin_nested():
        changed = db.execute(
            text("UPDATE memberships SET role = 'lead' WHERE space_id = :s AND user_id = :u"),
            {"s": team_id, "u": people.ids["bob"]},
        ).rowcount
    assert changed == 0
    with pytest.raises(ForbiddenError):
        team_service.invite(
            people.as_("bob"), team_id, InviteCreate(email=people.emails["carol"]), FakeMailer()
        )
    with pytest.raises(ForbiddenError):
        team_service.remove_member(people.as_("bob"), team_id, people.ids["alice"])  # the owner stays
    assert team_repository.my_role(db, team_id) == "member"
    team_service.remove_member(people.as_("bob"), team_id, people.ids["bob"])  # but Bob may leave
    assert team_repository.my_role(db, team_id) is None


def test_shared_goal_assigned_step_moves_sessions_and_shows_in_workload(db, people):
    team_id, _ = _team_with_bob(people)
    alice = people.as_("alice")
    space = user_repository.get_personal_space(db, alice.user_id)
    assert space is not None
    goal = Goal(
        space_id=space.id,
        created_by=alice.user_id,
        domain="launch",
        plan_shape="effort",
        title="Ship v1",
        deadline=alice.now() + timedelta(days=10),
        priority="medium",
        importance="normal",
        priority_score=50,
        status=GoalStatus.PLANNED,
    )
    db.add(goal)
    db.flush()
    step = Step(goal_id=goal.id, position=1, title="Write release notes", size="small", est_minutes=120)
    db.add(step)
    db.flush()
    start = _tomorrow(alice, 15)
    db.add(
        WorkSession(
            step_id=step.id, user_id=alice.user_id, starts_at=start, ends_at=start + timedelta(hours=1)
        )
    )
    db.flush()

    shared = team_service.share_goal(alice, team_id, goal.id)
    assert shared.steps[0].assignee_id is None
    bob = people.as_("bob")
    # A member may take a free step for himself, but not hand it to someone else.
    out = team_service.assign_step(bob, team_id, step.id, bob.user_id)
    assert out.moved_sessions == 1 and out.clashing_sessions == 0
    with pytest.raises(ForbiddenError):
        team_service.assign_step(bob, team_id, step.id, people.ids["alice"])

    window = (start - timedelta(hours=1), start + timedelta(hours=2))
    bobs = [i for i in calendar_service.list_calendar(bob, *window) if i.title == "Write release notes"]
    assert len(bobs) == 1 and bobs[0].goal_id == goal.id  # the goal detail page filters on it
    alice = people.as_("alice")
    assert "Write release notes" not in [i.title for i in calendar_service.list_calendar(alice, *window)]

    workload = {w.name: w for w in team_service.get_team(alice, team_id).workload}
    assert workload["Bob"].steps == 1 and workload["Bob"].estimate_minutes == 120
    assert workload["Bob"].booked_minutes == 60


def test_viewers_read_but_cannot_assign(db, people):
    alice = people.as_("alice")
    team = team_service.create_team(alice, "Mentors")
    out = team_service.invite(
        alice, team.id, InviteCreate(email=people.emails["carol"], role="viewer"), FakeMailer()
    )
    team_service.accept_invite(people.as_("carol"), out.link.rsplit("/", 1)[1])
    carol = people.as_("carol")
    assert team_service.get_team(carol, team.id).my_role == "viewer"
    with pytest.raises(ForbiddenError):
        team_service.share_goal(carol, team.id, uuid.uuid4())


def _shared_goal(people: People, team_id: uuid.UUID, owner: str = "alice") -> Goal:
    ctx = people.as_(owner)
    space = user_repository.get_personal_space(people.db, ctx.user_id)
    assert space is not None
    goal = Goal(
        space_id=space.id,
        created_by=ctx.user_id,
        domain="launch",
        plan_shape="effort",
        title="Ship v2",
        deadline=ctx.now() + timedelta(days=10),
        priority="medium",
        importance="normal",
        priority_score=50,
        status=GoalStatus.PLANNED,
    )
    people.db.add(goal)
    people.db.flush()
    team_service.share_goal(ctx, team_id, goal.id)
    return goal


def test_only_the_person_who_added_a_team_event_can_change_or_delete_it(db, people):
    """Security pass (gap A): RLS lets every member see a team-space event and would let any member
    DELETE it; the service now allows changes only by the person who added it."""
    team_id, _ = _team_with_bob(people)
    alice = people.as_("alice")
    start = _tomorrow(alice, 11)
    created = calendar_service.add_event(
        alice,
        EventCreate(title="Team demo", starts_at=start, ends_at=start + timedelta(hours=1), space_id=team_id),
    )
    event_id = created.event.id

    bob = people.as_("bob")
    assert "Team demo" in [
        i.title for i in calendar_service.list_calendar(bob, start, start + timedelta(hours=1))
    ]
    with pytest.raises(ForbiddenError):
        calendar_service.delete_event(bob, event_id)
    with pytest.raises(ForbiddenError):
        calendar_service.update_event(bob, event_id, EventUpdate(title="Cancelled by Bob"))

    alice = people.as_("alice")
    titles = [i.title for i in calendar_service.list_calendar(alice, start, start + timedelta(hours=1))]
    assert "Team demo" in titles and "Cancelled by Bob" not in titles  # untouched
    calendar_service.delete_event(alice, event_id)  # the owner still can
    assert "Team demo" not in [
        i.title for i in calendar_service.list_calendar(alice, start, start + timedelta(hours=1))
    ]


def test_a_member_cannot_archive_a_teammates_shared_goal(db, people):
    """Security pass (gap B): RLS lets any member update a team goal; archiving it hides it for
    everyone, so only its creator or the team's owner / a lead may do that."""
    team_id, _ = _team_with_bob(people)
    goal = _shared_goal(people, team_id, owner="alice")

    with pytest.raises(ForbiddenError):
        goal_service.archive_goal(people.as_("bob"), goal.id)
    assert goal_service.get_goal(people.as_("bob"), goal.id).status == GoalStatus.PLANNED

    alice = people.as_("alice")  # the creator (here also the team owner) can
    assert goal_service.archive_goal(alice, goal.id).status == GoalStatus.ARCHIVED


def test_a_lead_may_archive_a_shared_goal_a_viewer_may_not(db, people):
    alice = people.as_("alice")
    team = team_service.create_team(alice, "Crew")
    for name, role in (("bob", "lead"), ("carol", "viewer")):
        invite = InviteCreate(email=people.emails[name], role=role)
        out = team_service.invite(people.as_("alice"), team.id, invite, FakeMailer())
        team_service.accept_invite(people.as_(name), out.link.rsplit("/", 1)[1])
    goal = _shared_goal(people, team.id, owner="alice")
    with pytest.raises(ForbiddenError):
        goal_service.archive_goal(people.as_("carol"), goal.id)
    assert goal_service.archive_goal(people.as_("bob"), goal.id).status == GoalStatus.ARCHIVED
