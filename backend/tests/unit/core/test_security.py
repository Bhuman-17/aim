"""
The production sign-in path (AUTH_MODE=auth0) against a fake Auth0 (tests/fakes/fake_auth0.py): a
valid token works; expired, wrong audience, wrong issuer, wrong key, unsigned and incomplete tokens
are refused with 401 (never a 500); only a verified email is trusted. Also through the real app:
a protected route refuses a request without a valid token before any database work.
"""

import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app import main
from app.core import security
from app.core.config import Settings
from app.core.errors import UnauthorizedError
from tests.fakes.fake_auth0 import AUDIENCE, DOMAIN, NAMESPACE, FakeAuth0, new_key

AUTH0 = dict(auth_mode="auth0", auth0_domain=DOMAIN, api_audience=AUDIENCE, auth0_role_namespace=NAMESPACE)


@pytest.fixture()
def auth0(monkeypatch):
    fake = FakeAuth0()
    settings = Settings(_env_file=None, **AUTH0)  # type: ignore[call-arg]
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    with fake.serving() as url:
        monkeypatch.setattr(security, "_jwks_client", lambda domain: jwt.PyJWKClient(url))
        yield fake


def bearer(token: str) -> str:
    return f"Bearer {token}"


def test_a_valid_token_works_and_only_a_verified_email_is_trusted(auth0):
    claims = security.claims_from_header(bearer(auth0.token()))
    assert claims == security.AuthClaims(sub="auth0|test-user", email="asha@example.com", name="Asha")

    unverified = auth0.token(**{f"{NAMESPACE}/email_verified": False})
    assert security.claims_from_header(bearer(unverified)).email is None
    standard = auth0.token(**{f"{NAMESPACE}/email": None, "email": "ben@example.com", "email_verified": True})
    assert security.claims_from_header(bearer(standard)).email == "ben@example.com"
    no_email = auth0.token(**{f"{NAMESPACE}/email": None, f"{NAMESPACE}/name": None})
    assert security.claims_from_header(bearer(no_email)) == security.AuthClaims("auth0|test-user", None, None)


def test_an_email_is_never_used_as_the_name(auth0):
    # Auth0 puts the email (or its "+tag" form) in `name` for email sign-ups: use given_name/nickname.
    email_name = auth0.token(**{f"{NAMESPACE}/name": "asha+aim@example.com", "given_name": "Asha"})
    assert security.claims_from_header(bearer(email_name)).name == "Asha"
    only_email = auth0.token(**{f"{NAMESPACE}/name": "asha@example.com", "nickname": "asha+aim"})
    assert security.claims_from_header(bearer(only_email)).name is None


@pytest.mark.parametrize("verified", ["true", 1, "yes", None])
def test_an_email_is_trusted_only_when_email_verified_is_exactly_true(auth0, verified):
    token = auth0.token(**{f"{NAMESPACE}/email_verified": verified})
    assert security.claims_from_header(bearer(token)).email is None


@pytest.mark.parametrize(
    "case",
    [
        "expired",
        "wrong audience",
        "wrong issuer",
        "another key",
        "unknown key id",
        "no subject",
        "empty subject",
        "no expiry",
        "unsigned",
        "garbage",
    ],
)
def test_bad_tokens_are_refused_with_401(auth0, case):
    now = int(time.time())
    token = {
        "expired": lambda: auth0.token(iat=now - 3600, exp=now - 60),
        "wrong audience": lambda: auth0.token(aud="https://someone-else.example"),
        "wrong issuer": lambda: auth0.token(iss="https://evil.eu.auth0.com/"),
        "another key": lambda: auth0.token(key=new_key()),
        "unknown key id": lambda: auth0.token(kid="nope"),
        "no subject": lambda: auth0.token(sub=None),
        "empty subject": lambda: auth0.token(sub="  "),
        "no expiry": lambda: auth0.token(exp=None),
        "unsigned": lambda: jwt.encode(
            {"sub": "x", "aud": AUDIENCE, "iss": f"https://{DOMAIN}/"}, None, "none"
        ),
        "garbage": lambda: "not-a-token",
    }[case]()
    with pytest.raises(UnauthorizedError) as refused:
        security.claims_from_header(bearer(token))
    assert refused.value.status_code == 401


def test_no_header_or_not_bearer_asks_to_sign_in(auth0):
    for header in (None, "", "Basic abc", "Bearer"):
        with pytest.raises(UnauthorizedError, match="Sign in"):
            security.claims_from_header(header)


def test_the_local_sign_in_is_never_used_in_auth0_mode(auth0):
    assert not Settings(_env_file=None, **AUTH0).local_auth_allowed  # type: ignore[call-arg]
    with pytest.raises(UnauthorizedError):
        security.claims_from_header(None)


def test_protected_routes_refuse_bad_tokens_before_any_database_work(auth0):
    client = TestClient(main.create_app())
    now = int(time.time())
    for path in ("/api/v1/me", "/api/v1/goals", "/api/v1/teams", "/api/v1/documents"):
        assert client.get(path).status_code == 401, path
        expired = {"Authorization": bearer(auth0.token(iat=now - 3600, exp=now - 60))}
        answer = client.get(path, headers=expired)
        assert answer.status_code == 401 and answer.json()["code"] == "unauthorized", path
    chat = client.post("/api/v1/chat", json={"message": "hi"}, headers={"Authorization": bearer("x.y.z")})
    assert chat.status_code == 401
    assert client.get("/api/v1/health").status_code == 200  # the health check needs no token


def test_roles_come_from_the_namespaced_claim_and_only_strings_count(auth0):
    token = auth0.token(**{f"{NAMESPACE}/roles": ["user-aim", "admin-aim", 7, "", "admin-aim"]})
    assert security.claims_from_header(bearer(token)).roles == ("admin-aim", "user-aim")
    assert security.claims_from_header(bearer(auth0.token())).roles == ()
    not_a_list = auth0.token(**{f"{NAMESPACE}/roles": "admin-aim"})
    assert security.claims_from_header(bearer(not_a_list)).roles == ()


def test_local_login_roles_come_from_local_user_roles(monkeypatch):
    settings = Settings(_env_file=None, auth_mode="local", local_user_roles="admin-aim, reviewer-aim")  # type: ignore[call-arg]
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    assert security.claims_from_header(None).roles == ("admin-aim", "reviewer-aim")
    plain = Settings(_env_file=None, auth_mode="local")  # type: ignore[call-arg]
    monkeypatch.setattr(security, "get_settings", lambda: plain)
    assert security.claims_from_header(None).roles == ()
