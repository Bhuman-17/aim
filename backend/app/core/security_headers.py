"""
security_headers.py — Headers on every API response: no sniffing, no framing, no referrer, no caching
of private data, and HSTS in production.

Called by: app/main.py (create_app)
Calls:     nothing (plain ASGI middleware: it only adds headers to the response start, so the chat's
           streamed answers (SSE) pass through untouched)
Tested in: tests/unit/api/test_app_security.py
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "cache-control": "no-store",  # answers carry personal plans and calendars
}
CSP = "default-src 'none'; frame-ancestors 'none'"  # a JSON API is never a page
HSTS = "max-age=31536000; includeSubDomains"
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")  # the Swagger page needs scripts (development only)


class SecurityHeaders:
    def __init__(self, app: ASGIApp, hsts: bool) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        extra = dict(HEADERS)
        if not str(scope.get("path", "")).startswith(DOCS_PATHS):
            extra["content-security-policy"] = CSP
        if self.hsts:
            extra["strict-transport-security"] = HSTS

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers: list[Any] = list(message.get("headers", []))
                present = {name.decode().lower() for name, _ in headers}
                headers += [(k.encode(), v.encode()) for k, v in extra.items() if k not in present]
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


def add_security_headers(app: FastAPI, hsts: bool) -> None:
    app.add_middleware(SecurityHeaders, hsts=hsts)
