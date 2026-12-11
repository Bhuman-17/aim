"""
test_abuse_guard.py — Abuse protection: per-IP limits with a friendly 429 + Retry-After, the client IP
taken from the proxy's own X-Forwarded-For entry, and a friendly 413 for oversized bodies (declared
or streamed). Preflights are never limited.

Called by: pytest
Calls:     core/abuse_guard.py, core/rate_limit.py
Tested in: this file
"""

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.abuse_guard import AbuseGuard, GuardLimits, client_ip
from app.core.rate_limit import KeyedRateLimiter


def make_app(**limits: int) -> TestClient:
    app = FastAPI()

    @app.get("/api/v1/public/contact")
    def contact() -> dict:
        return {"ok": True}

    @app.get("/api/v1/goals")
    def goals() -> dict:
        return {"ok": True}

    @app.post("/api/v1/me/accept-terms")
    def accept() -> dict:
        return {"ok": True}

    @app.post("/api/v1/chat")
    async def chat(request: Request) -> dict:
        return {"size": len(await request.body())}

    @app.post("/api/v1/documents")
    async def upload(request: Request) -> dict:
        return {"size": len(await request.body())}

    app.add_middleware(AbuseGuard, limits=GuardLimits(**limits))
    return TestClient(app)


def test_public_endpoints_get_a_friendly_429_with_retry_after() -> None:
    client = make_app(public_per_minute=3, trusted_proxy_hops=0)
    assert all(client.get("/api/v1/public/contact").status_code == 200 for _ in range(3))
    blocked = client.get("/api/v1/public/contact")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"
    assert "wait a minute" in blocked.json()["message"]
    assert 1 <= int(blocked.headers["retry-after"]) <= 61
    assert client.get("/api/v1/goals").status_code == 200  # other routes keep their own (larger) budget


def test_account_actions_have_their_own_tighter_limit() -> None:
    client = make_app(account_per_minute=2, trusted_proxy_hops=0)
    assert [client.post("/api/v1/me/accept-terms").status_code for _ in range(3)] == [200, 200, 429]


def test_limits_are_per_ip_from_the_proxys_own_entry() -> None:
    client = make_app(public_per_minute=1, trusted_proxy_hops=1)
    a = {"x-forwarded-for": "6.6.6.6, 1.1.1.1"}  # the client typed 6.6.6.6; Render added 1.1.1.1
    b = {"x-forwarded-for": "6.6.6.6, 2.2.2.2"}
    assert client.get("/api/v1/public/contact", headers=a).status_code == 200
    assert client.get("/api/v1/public/contact", headers=a).status_code == 429
    assert client.get("/api/v1/public/contact", headers=b).status_code == 200


def test_client_ip_falls_back_to_the_socket() -> None:
    scope = {"headers": [], "client": ("9.9.9.9", 5000)}
    assert client_ip(scope, 1) == "9.9.9.9"
    scope = {"headers": [(b"x-forwarded-for", b"6.6.6.6, 1.1.1.1")], "client": ("10.0.0.1", 1)}
    assert client_ip(scope, 0) == "10.0.0.1"
    assert client_ip(scope, 2) == "6.6.6.6"
    assert client_ip(scope, 5) == "6.6.6.6"


def test_every_route_shares_one_overall_limit() -> None:
    client = make_app(per_minute=2, trusted_proxy_hops=0)
    assert [client.get("/api/v1/goals").status_code for _ in range(3)] == [200, 200, 429]


def test_preflight_is_never_limited() -> None:
    client = make_app(per_minute=1, trusted_proxy_hops=0)
    client.get("/api/v1/goals")
    assert client.options("/api/v1/goals").status_code != 429


def test_oversized_bodies_get_a_friendly_413() -> None:
    client = make_app(max_body_bytes=2000, max_upload_body_bytes=10_000, trusted_proxy_hops=0)
    assert client.post("/api/v1/chat", content=b"x" * 1000).json() == {"size": 1000}
    too_big = client.post("/api/v1/chat", content=b"x" * 3000)
    assert too_big.status_code == 413
    assert too_big.json()["code"] == "too_large"
    assert client.post("/api/v1/documents", content=b"x" * 5000).status_code == 200  # uploads may be larger
    assert client.post("/api/v1/documents", content=b"x" * 20_000).status_code == 413


def test_a_streamed_body_without_length_is_counted() -> None:
    client = make_app(max_body_bytes=2000, trusted_proxy_hops=0)

    def chunks():
        for _ in range(5):
            yield b"x" * 1000

    response = client.post("/api/v1/chat", content=chunks())
    assert response.status_code == 413


def test_keyed_limiter_frees_slots_after_a_minute_and_forgets_idle_keys() -> None:
    now = [0.0]
    limiter = KeyedRateLimiter(1, clock=lambda: now[0], max_keys=2)
    assert limiter.hit("a") == 0
    assert limiter.hit("a") > 0
    now[0] = 61.0
    assert limiter.hit("a") == 0
    limiter.hit("b")
    now[0] = 200.0
    limiter.hit("c")  # three keys tracked > max 2: idle ones are dropped
    assert len(limiter._calls) <= 2
