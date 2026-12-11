"""error_reporting.py — Sentry for the backend: on only when SENTRY_DSN is set, and built so that no
secret, token or user's own text can leave the server.

Two layers:
1. `sentry_options()`: sentry-sdk 3 collects a lot by default (local variables, request bodies, AI
   inputs/outputs, SQL values, user identity). Every one of those is switched off here; headers are an
   allow-list (content type and user agent only); cookies and query strings are never sent.
2. `scrub_event()` / `scrub_breadcrumb()` (before_send / before_breadcrumb): a second pass over what is
   left. The request keeps only method + path; exception messages are replaced (they can quote a goal
   or a chat line) while the exception type and stack trace (our code, not the user's data) stay;
   log breadcrumbs lose their message; HTTP breadcrumbs lose the query string.

Called by: app/main.py (create_app).  Calls: sentry_sdk (lazy import, only with a DSN).
Tested in: tests/unit/core/test_error_reporting.py.
"""

from __future__ import annotations

from typing import Any

from app.core.config import Settings

REDACTED = "[redacted]"
SAFE_HEADERS = ["content-type", "user-agent"]
# Exception types whose messages AIm writes itself and never fills with user text.
SAFE_MESSAGE_TYPES = {"TimeoutError", "ConnectionError", "OperationalError", "InterfaceError"}

Event = dict[str, Any]


def sentry_options(settings: Settings) -> dict[str, Any]:
    """The keyword arguments for sentry_sdk.init: everything that could carry personal data is off."""
    return {
        "dsn": settings.sentry_dsn,
        "environment": settings.app_env,
        "traces_sample_rate": 0.1,
        "max_request_body_size": "never",
        "max_breadcrumbs": 30,
        "data_collection": {
            "user_info": False,
            "http_bodies": [],
            "graphql": {"document": False, "variables": False},
            "gen_ai": {"inputs": False, "outputs": False},
            "mcp": {"inputs": False, "outputs": False},
            "database_query_data": False,
            "queues": False,
            "stack_frame_variables": False,
            "http_headers": {"request": {"mode": "allowlist", "terms": SAFE_HEADERS}},
            "cookies": {"mode": "off"},
            "url_query_params": {"mode": "off"},
        },
        "before_send": scrub_event,
        "before_breadcrumb": scrub_breadcrumb,
    }


def _path_only(url: Any) -> Any:
    return url.split("?", 1)[0].split("#", 1)[0] if isinstance(url, str) else url


def scrub_event(event: Event, hint: dict[str, Any] | None = None) -> Event:
    """Keep what helps fix a bug (where, which exception, which route); drop anything a person typed."""
    request = event.get("request")
    if isinstance(request, dict):
        headers = request.get("headers") or {}
        event["request"] = {
            "method": request.get("method"),
            "url": _path_only(request.get("url")),
            "headers": {k: v for k, v in headers.items() if k.lower() in SAFE_HEADERS},
        }
    event.pop("user", None)
    event.pop("extra", None)
    for value in (event.get("exception") or {}).get("values") or []:
        if value.get("type") not in SAFE_MESSAGE_TYPES:
            value["value"] = REDACTED
        for frame in (value.get("stacktrace") or {}).get("frames") or []:
            frame.pop("vars", None)
    if "logentry" in event:
        event["logentry"] = {"message": REDACTED}
    if isinstance(event.get("message"), str):
        event["message"] = REDACTED
    crumbs = event.get("breadcrumbs")
    if isinstance(crumbs, dict):
        crumbs["values"] = [c for c in (scrub_breadcrumb(c) for c in crumbs.get("values") or []) if c]
    return event


def scrub_breadcrumb(crumb: Event, hint: dict[str, Any] | None = None) -> Event | None:
    """Log lines can quote a user; HTTP calls can carry keys in the query string."""
    if crumb.get("category") in {"log", "logging"} or crumb.get("type") == "log":
        return {**crumb, "message": REDACTED, "data": {}}
    if crumb.get("type") == "http" or crumb.get("category") in {"httplib", "http"}:
        data = dict(crumb.get("data") or {})
        data.pop("http.query", None)
        data.pop("http.fragment", None)
        if "url" in data:
            data["url"] = _path_only(data["url"])
        return {**crumb, "data": data}
    return {**crumb, "message": REDACTED, "data": {}} if crumb.get("message") or crumb.get("data") else crumb


def init_error_reporting(settings: Settings) -> bool:
    """Start Sentry when a DSN is set. Returns whether it is on."""
    if not settings.sentry_dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(**sentry_options(settings))
    return True
