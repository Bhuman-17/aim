"""
test_demo.py — "Explore a demo": demo tokens are minted only when the demo is on, verify only with the
demo secret, expire, can't be forged with another key, and the demo account may only read.

Called by: pytest
Calls:     core/demo.py, core/security.py, api/deps.py, services/public_service.py
Tested in: this file
"""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app import main
from app.api.deps import read_only_demo
from app.core import demo, security
from app.core.config import Settings, get_settings
from app.core.errors import ForbiddenError, NotFoundError, UnauthorizedError
from app.services import public_service

SECRET = "s" * 40
ON = Settings(_env_file=None, demo_enabled=True, demo_token_secret=SECRET, auth_mode="auth0")  # type: ignore[call-arg]
OFF = Settings(_env_file=None, demo_enabled=False, demo_token_secret=SECRET)  # type: ignore[call-arg]


def test_a_minted_token_verifies_and_expires() -> None:
    now = datetime.now(UTC)
    token, expires = demo.mint_token(ON, now)
    assert expires - now == timedelta(minutes=ON.demo_token_minutes)
    assert demo.is_demo_token(token) and demo.verify(token, ON)
    old, _ = demo.mint_token(ON, now - timedelta(days=1))
    assert not demo.verify(old, ON)


def test_a_forged_or_foreign_token_is_refused() -> None:
    forged = jwt.encode(
        {"sub": demo.DEMO_SUB, "aud": demo.DEMO_AUDIENCE, "exp": 9999999999},
        "x" * 40,
        algorithm="HS256",
        headers={"kid": demo.DEMO_KID},
    )
    assert not demo.verify(forged, ON)
    unsigned = jwt.encode(
        {"sub": demo.DEMO_SUB, "aud": demo.DEMO_AUDIENCE, "exp": 9999999999},
        None,
        algorithm="none",
        headers={"kid": demo.DEMO_KID},
    )
    assert not demo.verify(unsigned, ON)
    other_sub = jwt.encode(
        {"sub": "auth0|someone", "aud": demo.DEMO_AUDIENCE, "exp": 9999999999},
        SECRET,
        algorithm="HS256",
        headers={"kid": demo.DEMO_KID},
    )
    assert not demo.verify(other_sub, ON)
    assert not demo.is_demo_token("not-a-jwt")


def test_tokens_stop_working_when_the_demo_is_switched_off() -> None:
    token, _ = demo.mint_token(ON, datetime.now(UTC))
    assert not demo.verify(token, OFF)


def test_claims_from_header_knows_the_demo(monkeypatch) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: ON)
    token, _ = demo.mint_token(ON, datetime.now(UTC))
    claims = security.claims_from_header(f"Bearer {token}")
    assert claims.sub == demo.DEMO_SUB and claims.roles == (demo.DEMO_ROLE,)
    expired, _ = demo.mint_token(ON, datetime.now(UTC) - timedelta(days=1))
    with pytest.raises(UnauthorizedError):
        security.claims_from_header(f"Bearer {expired}")


def test_the_demo_may_only_read() -> None:
    claims = security.AuthClaims(sub=demo.DEMO_SUB, email=None, name=None, roles=(demo.DEMO_ROLE,))
    read_only_demo(claims, "GET")
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        with pytest.raises(ForbiddenError):
            read_only_demo(claims, method)
    read_only_demo(security.AuthClaims(sub="auth0|x", email=None, name=None), "POST")  # real users: fine


def test_start_demo_only_when_on() -> None:
    assert demo.verify(public_service.start_demo(ON)["token"], ON)
    with pytest.raises(NotFoundError):
        public_service.start_demo(OFF)
    short = Settings(_env_file=None, demo_enabled=True, demo_token_secret="short")  # type: ignore[call-arg]
    with pytest.raises(NotFoundError):
        public_service.start_demo(short)


def test_demo_route_and_write_refusal_through_the_app(monkeypatch) -> None:
    monkeypatch.setattr(security, "get_settings", lambda: ON)
    app = main.create_app()
    app.dependency_overrides[get_settings] = lambda: ON
    client = TestClient(app)
    answer = client.post("/api/v1/public/demo")
    assert answer.status_code == 200
    token = answer.json()["token"]
    refused = client.post("/api/v1/goals", json={}, headers={"Authorization": f"Bearer {token}"})
    assert refused.status_code == 403
    assert "read-only demo" in refused.json()["message"]


def test_production_needs_a_long_demo_secret() -> None:
    problems = Settings(
        _env_file=None, app_env="production", demo_enabled=True, demo_token_secret="x"
    ).production_problems()  # type: ignore[call-arg]
    assert any("DEMO_TOKEN_SECRET" in p for p in problems)
