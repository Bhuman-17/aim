"""
security.py — Checks the login token on every request and reads who the user is.

Called by: api/deps.py (`get_user_context`)
Calls:     PyJWT (downloads Auth0's public keys once and caches them)
Tested in: tests/unit/core/test_security.py

How it works: the React app signs in with Auth0 and sends `Authorization: Bearer <token>`.
We verify the token's signature with Auth0's public key (RS256), and check it was issued by
our Auth0 domain for our API (issuer + audience). Only then do we trust the user id inside it.
In AUTH_MODE=local (development only) there is no token: everyone is the LOCAL_USER.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import jwt

from app.core.config import get_settings
from app.core.errors import UnauthorizedError


@dataclass(frozen=True)
class AuthClaims:
    """What we learn from a valid token. `sub` is Auth0's permanent id for the person."""

    sub: str
    email: str | None
    name: str | None


@lru_cache
def _jwks_client(domain: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"https://{domain}/.well-known/jwks.json")


def verify_token(token: str) -> AuthClaims:
    settings = get_settings()
    try:
        signing_key = _jwks_client(settings.auth0_domain).get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=settings.algorithms,
            audience=settings.api_audience,
            issuer=f"https://{settings.auth0_domain}/",
        )
    except jwt.PyJWTError as error:
        raise UnauthorizedError("Your session is invalid or has expired. Sign in again.") from error

    return AuthClaims(sub=payload["sub"], email=payload.get("email"), name=payload.get("name"))


def local_claims() -> AuthClaims:
    """The development login (AUTH_MODE=local). Refused in production by api/deps.py."""
    settings = get_settings()
    return AuthClaims(sub="local|developer", email=settings.local_user_email, name=settings.local_user_name)


def claims_from_header(authorization: str | None) -> AuthClaims:
    """Turn the Authorization header into claims, or explain why we can't."""
    settings = get_settings()
    if settings.local_auth_allowed:
        return local_claims()
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError("Sign in to continue.")
    return verify_token(authorization.split(" ", 1)[1])
