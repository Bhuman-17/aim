"""
demo.py — "Explore a demo": short-lived tokens for the shared, read-only demo account.

Called by: services/public_service.py (start_demo mints a token), core/security.py (claims_from_header
           recognises one), api/deps.py (a demo token may only read)
Calls:     PyJWT (HS256 with DEMO_TOKEN_SECRET)
Tested in: tests/unit/core/test_demo.py

The demo token is told apart from an Auth0 token by its own key id ("aim-demo") and audience, and is
checked ONLY with HS256 and the demo secret, so it can never pass for a real sign-in (and an Auth0
token is never checked with the demo secret). Every demo visitor is the same AIm user, DEMO_SUB, whose
data scripts/seed_demo.py writes and the nightly job resets. The demo can read everything and change
nothing: api/deps.py refuses every request that isn't a GET.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import jwt

from app.core.config import Settings

DEMO_SUB = "demo|aim-explorer"
DEMO_NAME = "Demo explorer"
DEMO_ROLE = "demo"
DEMO_KID = "aim-demo"
DEMO_AUDIENCE = "aim-demo"
READ_ONLY = "This is a read-only demo, so nothing can be changed here. Sign up free to plan your own goals."


def demo_ready(settings: Settings) -> bool:
    return settings.demo_enabled and len(settings.demo_token_secret) >= 32


def mint_token(settings: Settings, now: datetime) -> tuple[str, datetime]:
    """A demo token and when it expires."""
    expires = now + timedelta(minutes=settings.demo_token_minutes)
    payload = {
        "sub": DEMO_SUB,
        "aud": DEMO_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    token = jwt.encode(payload, settings.demo_token_secret, algorithm="HS256", headers={"kid": DEMO_KID})
    return token, expires


def is_demo_token(token: str) -> bool:
    try:
        return jwt.get_unverified_header(token).get("kid") == DEMO_KID
    except jwt.PyJWTError:
        return False


def verify(token: str, settings: Settings) -> bool:
    """True only for an unexpired demo token signed with this server's demo secret."""
    if not demo_ready(settings):
        return False
    try:
        payload = jwt.decode(
            token,
            settings.demo_token_secret,
            algorithms=["HS256"],
            audience=DEMO_AUDIENCE,
            options={"require": ["exp", "aud", "sub"]},
        )
    except jwt.PyJWTError:
        return False
    return payload.get("sub") == DEMO_SUB
