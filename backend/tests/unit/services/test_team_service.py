"""services/team_service.py pure parts: token hashing, the invite email, display names, slot limits,
and who may delete a team or unshare a goal (with fakes; the database side is in
tests/integration/test_team_management.py)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import ForbiddenError, NotFoundError, ValidationFailedError
from app.schemas.team_schemas import InviteCreate
from app.services import team_service


def test_tokens_are_stored_as_sha256_hashes():
    digest = team_service.hash_token("abc")
    assert len(digest) == 64 and digest != "abc" and digest == team_service.hash_token("abc")


def test_invite_email_explains_privacy_and_expiry():
    body = team_service.invite_email("Alice", "Launch crew", "member", "http://localhost:5173/join/t")
    assert "Launch crew" in body and "7 days" in body and "never what you are doing" in body
    assert body.count("http://localhost:5173/join/t") == 1


def test_names_never_come_from_the_email():
    # A1: an email (or the part before "@", or a "+tag") is never shown as a name
    assert team_service._name(" Priya ", "p@example.com") == "Priya"
    assert team_service._name(None, "sam.k+aim@example.com") == "Teammate"
    assert team_service._name("sam.k+aim@example.com", None) == "Teammate"
    assert team_service._name(None, None) == "Teammate"


@pytest.mark.parametrize("email", ["bob", "bob@", "@x.com", "a b@x.com", "bob@x"])
def test_bad_invite_emails_are_refused(email):
    with pytest.raises(ValueError):
        InviteCreate(email=email)


def test_invite_emails_are_lower_cased():
    assert InviteCreate(email=" Bob@Example.COM ").email == "bob@example.com"


def test_common_free_slots_window_is_limited(monkeypatch):
    monkeypatch.setattr(team_service, "_role", lambda ctx, space: "member")
    start = datetime(2026, 12, 7, tzinfo=UTC)
    with pytest.raises(ValidationFailedError, match="14 days"):
        team_service.common_free_slots(None, uuid.uuid4(), start, start + timedelta(days=15))  # type: ignore[arg-type]
    with pytest.raises(ValidationFailedError, match="after the start"):
        team_service.common_free_slots(None, uuid.uuid4(), start, start)  # type: ignore[arg-type]


# ---- Team management (delete / unshare / leave): the service refuses before the database is asked;
# the database functions (migration 0006) refuse again; their refusals become 403 / 404. ----


class _FakeDb:
    def __init__(self) -> None:
        self.expired = False

    def begin_nested(self):
        from contextlib import nullcontext

        return nullcontext()

    def expire_all(self) -> None:
        self.expired = True


class _Ctx:
    def __init__(self) -> None:
        self.db = _FakeDb()
        self.user_id = uuid.uuid4()


class _Goal:
    def __init__(self, space_id: uuid.UUID, created_by: uuid.UUID | None = None) -> None:
        self.space_id = space_id
        self.created_by = created_by or uuid.uuid4()  # someone else, unless given


def _calls(
    monkeypatch, role: str, goal_space: uuid.UUID | None = None, creator: uuid.UUID | None = None
) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(team_service, "_role", lambda ctx, space: role)
    monkeypatch.setattr(
        team_service.team_repository, "delete_team", lambda db, s: calls.append("delete") or 2
    )
    monkeypatch.setattr(
        team_service.team_repository, "unshare_goal", lambda db, g: calls.append("unshare") or 1
    )
    goal = _Goal(goal_space, creator) if goal_space else None
    monkeypatch.setattr(team_service.goal_repository, "get_goal", lambda db, g: goal)
    return calls


@pytest.mark.parametrize("role", ["lead", "member", "viewer"])
def test_only_the_owner_can_delete_a_team(monkeypatch, role):
    calls = _calls(monkeypatch, role)
    with pytest.raises(ForbiddenError, match="owner"):
        team_service.delete_team(_Ctx(), uuid.uuid4())  # type: ignore[arg-type]
    assert calls == []  # the database was never asked


@pytest.mark.parametrize("role", ["lead", "member", "viewer"])
def test_only_the_owner_or_the_sharer_can_unshare_a_goal(monkeypatch, role):
    team = uuid.uuid4()
    calls = _calls(monkeypatch, role, goal_space=team)  # someone else shared it
    with pytest.raises(ForbiddenError, match="owner or the person who shared it"):
        team_service.unshare_goal(_Ctx(), team, uuid.uuid4())  # type: ignore[arg-type]
    assert calls == []


@pytest.mark.parametrize("role", ["lead", "member", "viewer"])
def test_the_sharer_can_unshare_their_own_goal(monkeypatch, role):
    team, ctx = uuid.uuid4(), _Ctx()
    calls = _calls(monkeypatch, role, goal_space=team, creator=ctx.user_id)
    assert team_service.unshare_goal(ctx, team, uuid.uuid4()).moved_sessions == 1  # type: ignore[arg-type]
    assert calls == ["unshare"] and ctx.db.expired


def test_the_owner_deletes_and_unshares_through_the_database_functions(monkeypatch):
    team = uuid.uuid4()
    calls = _calls(monkeypatch, "owner", goal_space=team)
    ctx = _Ctx()
    assert team_service.unshare_goal(ctx, team, uuid.uuid4()).moved_sessions == 1  # type: ignore[arg-type]
    assert team_service.delete_team(ctx, team).moved_sessions == 2  # type: ignore[arg-type]
    assert calls == ["unshare", "delete"] and ctx.db.expired


def test_unsharing_a_goal_of_another_team_is_not_found(monkeypatch):
    _calls(monkeypatch, "owner", goal_space=uuid.uuid4())
    with pytest.raises(NotFoundError):
        team_service.unshare_goal(_Ctx(), uuid.uuid4(), uuid.uuid4())  # type: ignore[arg-type]


@pytest.mark.parametrize(("sqlstate", "error"), [("42501", ForbiddenError), ("P0002", NotFoundError)])
def test_database_refusals_become_clear_errors(sqlstate, error):
    from sqlalchemy.exc import DBAPIError

    class OrigError(Exception):
        pass

    orig = OrigError("refused")
    orig.sqlstate = sqlstate  # type: ignore[attr-defined]

    def refuse() -> int:
        raise DBAPIError("SELECT app_delete_team(...)", {}, orig)

    with pytest.raises(error):
        team_service._definer(_Ctx(), refuse, "Team")  # type: ignore[arg-type]
