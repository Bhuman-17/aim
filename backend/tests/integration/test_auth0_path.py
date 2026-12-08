"""
The production sign-in path end to end (AUTH_MODE=auth0), against a fake Auth0 and the real database:
a valid token reaches GET /api/v1/me, which creates the user with their VERIFIED email (so team
invites can match it) and their name; the same token next time is the same user; another user's
token sees only their own account.

The request's database session is replaced by this test's transaction (SET LOCAL ROLE pilot_app,
like the app), rolled back at the end: nothing is left in the database. The auth_sub starts with
"test|" so the leftover guard (conftest.py) would notice if anything were.
Skipped when no database is configured (tests/integration/db_target.py).
"""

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
from app.db.session import add_connect_retry
from tests.fakes.fake_auth0 import AUDIENCE, DOMAIN, NAMESPACE, FakeAuth0
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)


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
def client(db, monkeypatch):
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
    def test_session():  # instead of a committed transaction per request
        yield db

    monkeypatch.setattr(deps, "open_session", test_session)
    with fake.serving() as url:
        monkeypatch.setattr(security, "_jwks_client", lambda domain: jwt.PyJWKClient(url))
        yield TestClient(main.create_app()), fake


def test_a_valid_token_creates_the_user_with_their_verified_email(client):
    http, fake = client
    sub = f"test|auth0-{uuid.uuid4().hex[:10]}"
    headers = {"Authorization": f"Bearer {fake.token(sub=sub)}"}

    first = http.get("/api/v1/me", headers=headers)
    assert first.status_code == 200, first.text
    me = first.json()
    assert me["email"] == "asha@example.com" and me["display_name"] == "Asha"
    assert me["terms_accepted_at"] is None  # the consent screen comes first
    assert [s["kind"] for s in me["spaces"]] == ["personal"]

    again = http.get("/api/v1/me", headers=headers).json()
    assert again["id"] == me["id"]  # the same person next time

    ben_token = fake.token(
        sub=f"test|auth0-{uuid.uuid4().hex[:10]}", **{f"{NAMESPACE}/email": "ben@example.com"}
    )
    other = {"Authorization": f"Bearer {ben_token}"}
    ben = http.get("/api/v1/me", headers=other).json()
    assert ben["id"] != me["id"] and ben["email"] == "ben@example.com"
    assert http.get("/api/v1/goals", headers=other).json() == []  # nobody else's data


def test_an_unverified_email_is_not_stored(client):
    http, fake = client
    sub = f"test|auth0-{uuid.uuid4().hex[:10]}"
    token = fake.token(sub=sub, **{f"{NAMESPACE}/email_verified": False})
    me = http.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["email"] is None  # an invite for that address can't be accepted with this account
