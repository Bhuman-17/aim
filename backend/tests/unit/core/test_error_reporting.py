"""test_error_reporting.py — Sentry stays off without a DSN, and nothing a user typed, no token and no
secret survives the scrubber (D12). A real sentry_sdk client with a capturing transport checks the
whole path, not only the helper functions."""

from __future__ import annotations

from typing import Any

import sentry_sdk

from app.core.config import Settings
from app.core.error_reporting import (
    REDACTED,
    init_error_reporting,
    scrub_breadcrumb,
    scrub_event,
    sentry_options,
)

SECRET_GOAL = "Plan my divorce from Ravi before March"
TOKEN = "Bearer eyJhbGciOiJSUzI1NiJ9.secret"


def _settings(dsn: str = "") -> Settings:
    return Settings(_env_file=None, sentry_dsn=dsn)  # type: ignore[call-arg]


def test_off_without_a_dsn() -> None:
    assert init_error_reporting(_settings()) is False


def test_scrub_event_drops_bodies_headers_user_and_messages() -> None:
    event: dict[str, Any] = {
        "request": {
            "method": "POST",
            "url": "https://api.example/api/v1/chat?token=abc",
            "data": {"message": SECRET_GOAL},
            "cookies": {"session": "x"},
            "query_string": "token=abc",
            "headers": {"Authorization": TOKEN, "Content-Type": "application/json", "Cookie": "s=1"},
        },
        "user": {"id": "u1", "email": "a@b.c"},
        "extra": {"goal": SECRET_GOAL},
        "exception": {
            "values": [
                {
                    "type": "ValueError",
                    "value": f"bad goal: {SECRET_GOAL}",
                    "stacktrace": {"frames": [{"function": "f", "vars": {"text": SECRET_GOAL}}]},
                }
            ]
        },
        "logentry": {"message": f"user said {SECRET_GOAL}"},
    }
    out = scrub_event(event)
    assert out["request"] == {
        "method": "POST",
        "url": "https://api.example/api/v1/chat",
        "headers": {"Content-Type": "application/json"},
    }
    assert "user" not in out and "extra" not in out
    value = out["exception"]["values"][0]
    assert value["type"] == "ValueError" and value["value"] == REDACTED
    assert "vars" not in value["stacktrace"]["frames"][0]
    assert SECRET_GOAL not in repr(out) and "eyJ" not in repr(out) and "token=abc" not in repr(out)


def test_breadcrumbs_lose_log_text_and_query_strings() -> None:
    log = scrub_breadcrumb({"category": "log", "message": SECRET_GOAL, "data": {"x": SECRET_GOAL}})
    assert log is not None and log["message"] == REDACTED and log["data"] == {}
    http = scrub_breadcrumb(
        {
            "type": "http",
            "data": {"url": "https://api.tavily.com/search?api_key=k", "http.query": "api_key=k"},
        }
    )
    assert http is not None and http["data"] == {"url": "https://api.tavily.com/search"}


def test_options_switch_off_everything_personal() -> None:
    dc = sentry_options(_settings("https://k@o1.ingest.sentry.io/1"))["data_collection"]
    assert dc["user_info"] is False and dc["http_bodies"] == [] and dc["stack_frame_variables"] is False
    assert dc["gen_ai"] == {"inputs": False, "outputs": False} and dc["database_query_data"] is False
    assert dc["cookies"] == {"mode": "off"} and dc["url_query_params"] == {"mode": "off"}


def test_end_to_end_through_a_real_client() -> None:
    sent: list[dict[str, Any]] = []

    class Capture(sentry_sdk.transport.Transport):
        def capture_envelope(self, envelope: Any) -> None:
            for item in envelope.items:
                if item.payload.json:
                    sent.append(item.payload.json)

    options = sentry_options(_settings("https://k@o1.ingest.sentry.io/1"))
    options["traces_sample_rate"] = 0.0
    sentry_sdk.init(**options, transport=Capture, default_integrations=False)
    try:
        sentry_sdk.add_breadcrumb(category="log", message=SECRET_GOAL)

        def plan(text: str) -> None:
            raise ValueError(f"cannot plan {text}")

        try:
            plan(SECRET_GOAL)
        except ValueError as exc:
            sentry_sdk.capture_exception(exc)
        sentry_sdk.flush()
    finally:
        sentry_sdk.init()  # back to no client
    assert sent, "the event should still be reported"
    assert SECRET_GOAL not in repr(sent)
    assert sent[0]["exception"]["values"][0]["type"] == "ValueError"
