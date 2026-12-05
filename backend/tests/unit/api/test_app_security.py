"""
App-level safety, without a database or a model: health and readiness, CORS (only FRONTEND_URL, no
credentials), security headers, and production mode (docs off, unsafe settings refuse to start).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app.core.config import Settings, get_settings
from app.services import health_service

PROD = {
    "app_env": "production",
    "auth_mode": "auth0",
    "auth0_domain": "aim.eu.auth0.com",
    "api_audience": "https://api.aim.example",
    "frontend_url": "https://aim.example",
    "db_url": "postgresql+psycopg://pilot_app:x@db.example:5432/aim",
    "db_migration_url": "postgresql+psycopg://pilot_owner:y@db.example:5432/aim",
    "openai_api_key": "sk-test",
    "log_level": "INFO",
}


def _client(monkeypatch: pytest.MonkeyPatch, **settings: object) -> TestClient:
    values = Settings(_env_file=None, **settings)  # type: ignore[call-arg]
    monkeypatch.setattr(main, "get_settings", lambda: values)
    return TestClient(main.create_app())


def test_liveness_needs_no_database(monkeypatch):
    client = _client(monkeypatch, frontend_url="http://localhost:5173")
    assert client.get("/api/v1/health").json() == {"status": "ok"}


@pytest.mark.parametrize(("ready", "code", "status"), [(True, 200, "ok"), (False, 503, "unavailable")])
def test_readiness_reports_the_database(monkeypatch, ready, code, status):
    monkeypatch.setattr(health_service, "database_ready", lambda: ready)
    response = _client(monkeypatch, frontend_url="http://localhost:5173").get("/api/v1/health/ready")
    assert response.status_code == code and response.json()["status"] == status


def test_readiness_never_raises(monkeypatch):
    def broken():
        raise OSError("postgresql://secret@host")

    monkeypatch.setattr(health_service, "open_session", broken)
    assert health_service.database_ready() is False


def test_cors_allows_only_the_web_app_and_no_credentials(monkeypatch):
    client = _client(monkeypatch, frontend_url="http://localhost:5173")
    ask = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization"}
    ok = client.options("/api/v1/goals", headers={"Origin": "http://localhost:5173", **ask})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in ok.headers
    other = client.options("/api/v1/goals", headers={"Origin": "https://evil.example", **ask})
    assert "access-control-allow-origin" not in other.headers


def test_security_headers_on_every_answer(monkeypatch):
    response = _client(monkeypatch, frontend_url="http://localhost:5173").get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert "strict-transport-security" not in response.headers  # development: plain http


def test_production_hides_docs_and_adds_hsts(monkeypatch):
    client = _client(monkeypatch, **PROD)
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/api/v1/health").headers["strict-transport-security"].startswith("max-age=")


@pytest.mark.parametrize(
    ("change", "complaint"),
    [
        ({"auth_mode": "local"}, "AUTH_MODE"),
        ({"frontend_url": "http://aim.example"}, "FRONTEND_URL"),
        ({"frontend_url": "https://localhost:5173"}, "FRONTEND_URL"),
        ({"db_url": PROD["db_migration_url"]}, "app role"),
        ({"db_url": "postgresql+psycopg://pilot_app:x@localhost:5432/aim"}, "DB_URL"),
        ({"openai_api_key": ""}, "OPENAI_API_KEY"),
        ({"log_level": "debug"}, "DEBUG"),
        ({"auth0_domain": ""}, "AUTH0_DOMAIN"),
    ],
)
def test_unsafe_production_settings_refuse_to_start(monkeypatch, change, complaint):
    with pytest.raises(RuntimeError, match=complaint) as error:
        _client(monkeypatch, **{**PROD, **change})
    assert "sk-test" not in str(error.value) and "x@" not in str(error.value)  # names, never values


def test_safe_production_settings_start(monkeypatch):
    assert Settings(_env_file=None, **PROD).production_problems() == []  # type: ignore[call-arg]
    _client(monkeypatch, **PROD)


def test_get_settings_is_the_cached_reader():
    assert get_settings() is get_settings()


def test_streamed_answers_pass_through_the_headers_middleware():
    """The chat streams Server-Sent Events: the middleware must add headers without buffering the body."""
    from fastapi import FastAPI
    from fastapi.responses import StreamingResponse

    from app.core.security_headers import add_security_headers

    app = FastAPI()
    add_security_headers(app, hsts=False)

    @app.get("/stream")
    def stream() -> StreamingResponse:
        return StreamingResponse(
            (f"event: message\ndata: {i}\n\n" for i in range(3)), media_type="text/event-stream"
        )

    response = TestClient(app).get("/stream")
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-store"
    assert response.text.count("event: message") == 3
