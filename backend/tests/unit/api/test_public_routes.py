"""test_public_routes.py — The Contact page's support email comes from SUPPORT_EMAIL, with no login."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app import main
from app.core.config import Settings, get_settings


def _client(**values: object) -> TestClient:
    settings = Settings(_env_file=None, frontend_url="http://localhost:5173", **values)  # type: ignore[call-arg]
    app = main.create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_support_email_is_public() -> None:
    answer = _client(support_email="help@aim.example").get("/api/v1/public/contact")
    assert answer.status_code == 200 and answer.json() == {"support_email": "help@aim.example"}


def test_no_email_set_gives_null() -> None:
    assert _client(support_email="").get("/api/v1/public/contact").json() == {"support_email": None}
