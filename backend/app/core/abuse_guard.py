"""
abuse_guard.py — Abuse protection in front of every API route: a per-IP rate limit and a body size limit.

Called by: app/main.py (create_app, inside CORS so a browser can still read the 429)
Calls:     core/rate_limit.py (KeyedRateLimiter)
Tested in: tests/unit/core/test_abuse_guard.py

Three per-IP limits, each "at most N requests per minute":
  * public  — no sign-in needed (/public/*, /health): RATE_LIMIT_PUBLIC_PER_MINUTE
  * account — sign-in-adjacent actions (accept terms, delete account, join a team, invite):
              RATE_LIMIT_ACCOUNT_PER_MINUTE
  * all     — every API request from one IP: RATE_LIMIT_PER_MINUTE
A request over a limit gets a friendly 429 {"code": "rate_limited", "message": ...} with Retry-After.
Bodies over MAX_BODY_BYTES (MAX_UPLOAD_BODY_BYTES for PDF uploads) get a friendly 413, checked from
Content-Length and, when that is missing, while the body is read.

The client IP: behind Render's proxy the socket peer is the proxy, so the IP is taken from
X-Forwarded-For, counting TRUSTED_PROXY_HOPS entries from the right (what the proxy itself added;
entries further left could be typed by the client). Limits live in this process's memory: each server
process counts on its own, which is enough to stop floods from one address. OPTIONS preflights and the
chat's streamed answers are never touched.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.rate_limit import KeyedRateLimiter

PUBLIC_PREFIXES = ("/api/v1/public/", "/api/v1/health", "/health")
ACCOUNT_PATHS = (
    "/api/v1/me/accept-terms",
    "/api/v1/me/delete-account",
    "/api/v1/me/export",
    "/api/v1/teams/invites/accept",
)
ACCOUNT_SUFFIXES = ("/invites",)  # POST /teams/{id}/invites sends an email
UPLOAD_PATHS = ("/api/v1/documents",)
BODY_METHODS = {"POST", "PUT", "PATCH"}

RATE_LIMITED = "You're sending requests faster than AIm can take them. Please wait a minute and try again."
TOO_LARGE = "That request is too large. Please send something smaller."


@dataclass(frozen=True)
class GuardLimits:
    per_minute: int = 300
    public_per_minute: int = 60
    account_per_minute: int = 20
    max_body_bytes: int = 1_000_000
    max_upload_body_bytes: int = 16 * 1024 * 1024
    trusted_proxy_hops: int = 1


class BodyTooLargeError(Exception):
    pass


def client_ip(scope: Scope, hops: int) -> str:
    """The caller's address: from X-Forwarded-For when behind a trusted proxy, else the socket peer."""
    if hops > 0:
        for name, value in scope.get("headers") or []:
            if name == b"x-forwarded-for":
                parts = [p.strip() for p in value.decode("latin-1").split(",") if p.strip()]
                if parts:
                    return parts[-min(hops, len(parts))]
    client = scope.get("client")
    return str(client[0]) if client else "unknown"


def _header(scope: Scope, wanted: bytes) -> str | None:
    for name, value in scope.get("headers") or []:
        if name == wanted:
            return str(value.decode("latin-1"))
    return None


class AbuseGuard:
    def __init__(self, app: ASGIApp, limits: GuardLimits) -> None:
        self.app = app
        self.limits = limits
        self.everything = KeyedRateLimiter(limits.per_minute)
        self.public = KeyedRateLimiter(limits.public_per_minute)
        self.account = KeyedRateLimiter(limits.account_per_minute)

    def _groups(self, path: str, method: str) -> list[KeyedRateLimiter]:
        groups = [self.everything]
        if path.startswith(PUBLIC_PREFIXES):
            groups.append(self.public)
        elif path in ACCOUNT_PATHS or (method == "POST" and path.endswith(ACCOUNT_SUFFIXES)):
            groups.append(self.account)
        return groups

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return
        path, method = str(scope.get("path", "")), str(scope.get("method", ""))

        ip = client_ip(scope, self.limits.trusted_proxy_hops)
        for limiter in self._groups(path, method):
            wait = limiter.hit(ip)
            if wait:
                await _reply(send, 429, "rate_limited", RATE_LIMITED, {"retry-after": str(wait)})
                return

        if method not in BODY_METHODS:
            await self.app(scope, receive, send)
            return
        limit = (
            self.limits.max_upload_body_bytes if path.startswith(UPLOAD_PATHS) else self.limits.max_body_bytes
        )
        declared = _header(scope, b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await _reply(send, 413, "too_large", TOO_LARGE)
            return

        seen = 0
        started = False

        async def counted_receive() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise BodyTooLargeError
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counted_receive, tracked_send)
        except BodyTooLargeError:
            if not started:
                await _reply(send, 413, "too_large", TOO_LARGE)


async def _reply(
    send: Send, status: int, code: str, message: str, extra: dict[str, str] | None = None
) -> None:
    body = json.dumps({"code": code, "message": message}).encode()
    headers: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode()),
    ]
    headers += [(k.encode(), v.encode()) for k, v in (extra or {}).items()]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def add_abuse_guard(app: FastAPI, limits: GuardLimits) -> None:
    app.add_middleware(AbuseGuard, limits=limits)
