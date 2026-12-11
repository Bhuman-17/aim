"""
test_email_sync.py — Every sign-in keeps the user's VERIFIED email up to date (migration 0010,
app_sign_in), through the real Auth0 path (fake Auth0, real database, AUTH_MODE=auth0):
  - an unverified first sign-in stores no email; a later verified sign-in fills it in;
  - an unverified token never changes a stored email; a new verified one replaces an outdated one;
  - a team invite sent to that email while it was missing can be accepted afterwards;
  - it never takes or changes another user's email (logged, by user id only).

Called by: pytest (integration; skipped without a database or before 0010 is applied)
Calls:     app.main over HTTP, services/team_service.py, tests/fakes/fake_auth0.py
Tested in: this file

The request's database session is this test's transaction (SET LOCAL ROLE pilot_app, like the
app), rolled back at the end. Every auth_sub starts with "test|" for the leftover guard.
"""

import logging
import uuid
from contextlib import contextmanager

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app import main
from app.api import deps
from app.core import security
from app.core.config import Settings
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.schemas.team_schemas import InviteCreate
from app.services import team_service
from tests.fakes.fake_auth0 import AUDIENCE, DOMAIN, NAMESPACE, FakeAuth0
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = [pytest.mark.skipif(not DB_URL, reason=SKIP_REASON), pytest.mark.usefixtures("teams_enabled")]


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


@pytest.fixture()
def db():
    engine = create_engine((DB_URL or "").replace("postgresql://", "postgresql+psycopg://", 1))
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


@pytest.fixture()
def auth(db, monkeypatch):
    fake = FakeAuth0()
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        auth_mode="auth0",
        auth0_domain=DOMAIN,
        api_audience=AUDIENCE,
        auth0_role_namespace=NAMESPACE,
    )
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_settings", lambda: settings)

    @contextmanager
    def test_session():  # each request sees fresh rows, like its own session in the app
        db.expire_all()
        yield db

    monkeypatch.setattr(deps, "open_session", test_session)
    with fake.serving() as url:
        monkeypatch.setattr(security, "_jwks_client", lambda domain: jwt.PyJWKClient(url))
        yield TestClient(main.create_app()), fake


def _tag() -> str:
    return uuid.uuid4().hex[:10]


def _headers(fake: FakeAuth0, sub: str, email: str | None, verified: object = True) -> dict[str, str]:
    token = fake.token(sub=sub, **{f"{NAMESPACE}/email": email, f"{NAMESPACE}/email_verified": verified})
    return {"Authorization": f"Bearer {token}"}


def _me(http: TestClient, headers: dict[str, str]) -> dict:
    response = http.get("/api/v1/me", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _stored_email(db: Session, user_id: uuid.UUID | str) -> str | None:
    """Read any user's row as the owner role (RLS hides other users from pilot_app)."""
    db.execute(text("RESET ROLE"))
    try:
        return db.execute(text("SELECT email FROM users WHERE id = :i"), {"i": str(user_id)}).scalar_one()
    finally:
        db.execute(text("SET LOCAL ROLE pilot_app"))


def test_an_unverified_then_verified_sign_in_fills_the_email(auth, db):
    http, fake = auth
    sub, email = f"test|sync-{_tag()}", f"late-{_tag()}@example.com"

    first = _me(http, _headers(fake, sub, email, verified=False))
    assert first["email"] is None  # unverified: not stored

    second = _me(http, _headers(fake, sub, email.upper(), verified=True))
    assert second["id"] == first["id"] and second["email"] == email  # filled in, lower case
    assert _me(http, _headers(fake, sub, email))["email"] == email  # next time: unchanged

    other = f"not-yet-{_tag()}@example.com"
    for not_true in (False, "true", 1, None):  # only email_verified == true counts
        assert _me(http, _headers(fake, sub, other, verified=not_true))["email"] == email
    assert _stored_email(db, first["id"]) == email


def test_a_new_verified_email_replaces_an_outdated_one(auth):
    http, fake = auth
    sub, old, new = f"test|sync-{_tag()}", f"old-{_tag()}@example.com", f"new-{_tag()}@example.com"
    assert _me(http, _headers(fake, sub, old))["email"] == old
    assert _me(http, _headers(fake, sub, new))["email"] == new


def test_a_pending_invite_can_be_accepted_after_the_email_is_verified(auth, db):
    http, fake = auth
    tag = _tag()
    alice_id = get_or_create_user_id(db, f"test|alice-{tag}", f"alice-{tag}@example.com", "Alice")
    set_current_user(db, alice_id)
    alice = UserContext(db=db, user_id=alice_id)
    team = team_service.create_team(alice, "Launch crew")
    bob_email = f"bob-{tag}@example.com"
    out = team_service.invite(alice, team.id, InviteCreate(email=bob_email, role="member"), FakeMailer())
    token = out.link.rsplit("/", 1)[1]

    bob_sub = f"test|bob-{tag}"
    unverified = _headers(fake, bob_sub, bob_email, verified=False)
    refused = http.post("/api/v1/teams/invites/accept", json={"token": token}, headers=unverified)
    assert refused.status_code == 403  # no email yet: the invite can't be matched

    verified = _headers(fake, bob_sub, bob_email, verified=True)
    accepted = http.post("/api/v1/teams/invites/accept", json={"token": token}, headers=verified)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["team_id"] == str(team.id)
    teams = http.get("/api/v1/teams", headers=verified).json()
    assert [t["id"] for t in teams] == [str(team.id)]


def test_it_never_takes_or_changes_another_users_email(auth, db, caplog):
    http, fake = auth
    tag = _tag()
    carol_email = f"carol-{tag}@example.com"
    carol_id = get_or_create_user_id(db, f"test|carol-{tag}", carol_email, "Carol")

    caplog.set_level(logging.WARNING, logger="app.db.session")
    mallory = _me(http, _headers(fake, f"test|mallory-{tag}", carol_email.upper()))
    assert mallory["email"] is None  # new user, address already taken: not copied
    assert _stored_email(db, carol_id) == carol_email  # Carol's untouched

    own = f"mallory-{tag}@example.com"
    sub = f"test|mallory2-{tag}"
    assert _me(http, _headers(fake, sub, own))["email"] == own
    assert _me(http, _headers(fake, sub, carol_email))["email"] == own  # keeps their own
    assert _stored_email(db, carol_id) == carol_email

    warnings = [r.getMessage() for r in caplog.records if "already has it" in r.getMessage()]
    assert len(warnings) == 2 and mallory["id"] in warnings[0]
    assert all(carol_email not in w for w in warnings)  # the address itself is never logged
