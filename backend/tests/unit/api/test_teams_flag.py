"""TEAMS_ENABLED (default false): Teams are hidden in v2, so every /teams endpoint answers 404 to a
signed-in caller; a missing token is still 401 first (scripts/smoke.sh checks that)."""

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.config import Settings
from app.core.errors import NotFoundError
from app.core.security import AuthClaims


def test_the_gate_is_closed_by_default(monkeypatch):
    monkeypatch.setattr(deps, "get_settings", lambda: Settings(_env_file=None))  # type: ignore[call-arg]
    with pytest.raises(NotFoundError):
        deps.teams_on(AuthClaims(sub="local|x", email=None, name=None, roles=()))


def test_the_gate_opens_with_the_flag(monkeypatch):
    on = Settings(_env_file=None, teams_enabled=True)  # type: ignore[call-arg]
    monkeypatch.setattr(deps, "get_settings", lambda: on)
    assert deps.teams_on(AuthClaims(sub="local|x", email=None, name=None, roles=())) is None


def test_no_token_is_still_401_not_404(monkeypatch):
    from app.main import create_app

    prod_like = Settings(_env_file=None, auth_mode="auth0")  # type: ignore[call-arg]
    monkeypatch.setattr(deps, "get_settings", lambda: prod_like)
    monkeypatch.setattr("app.core.security.get_settings", lambda: prod_like)
    client = TestClient(create_app())
    assert client.get("/api/v1/teams").status_code == 401
