"""
security.py — Checks the login token on every request and reads who the user is.

Called by: api/deps.py (`get_user_context`)
Calls:     PyJWT (downloads Auth0's public keys once and caches them), core/demo.py (demo tokens)
Tested in: tests/unit/core/test_security.py (a fake Auth0: local JWKS server, test-signed tokens)

How it works: the React app signs in with Auth0 and sends `Authorization: Bearer <token>`.
We verify the token's signature with Auth0's public key (RS256), and check it was issued by
our Auth0 domain for our API (issuer + audience), is not expired, and names a user (`sub`).
Only then do we trust the user id inside it.
In AUTH_MODE=local (development only) there is no token: everyone is the LOCAL_USER.

Email and name: Auth0 ACCESS tokens carry no email by default, and team invites are accepted by
matching the signed-in user's email. So an Auth0 Action adds them as namespaced custom claims
(`<AUTH0_ROLE_NAMESPACE>/email`, `/email_verified`, `/name`; docs/DEPLOY_CHECKLIST.md). We also accept
the standard `email` / `email_verified` / `name`. An email counts only when it is VERIFIED:
otherwise someone could sign up with another person's address and accept their invite.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt

from app.core import demo
from app.core.config import get_settings
from app.core.errors import UnauthorizedError
from app.skills.display_name import pick_name


@dataclass(frozen=True)
class AuthClaims:
    """What we learn from a valid token. `sub` is Auth0's permanent id for the person."""

    sub: str
    email: str | None
    name: str | None
    roles: tuple[str, ...] = ()  # e.g. ("admin-aim",): the <AUTH0_ROLE_NAMESPACE>/roles claim


@lru_cache
def _jwks_client(domain: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"https://{domain}/.well-known/jwks.json")


REQUIRED_CLAIMS = ["exp", "iss", "aud", "sub"]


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
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.PyJWTError as error:
        raise UnauthorizedError("Your session is invalid or has expired. Sign in again.") from error
    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise UnauthorizedError("Your session is invalid or has expired. Sign in again.")
    return AuthClaims(
        sub=sub,
        email=_verified_email(payload),
        # Never an email as a name: name, then given_name, then nickname, else None (the app asks).
        name=pick_name(_claim(payload, "name"), _claim(payload, "given_name"), _claim(payload, "nickname")),
        roles=_roles(payload),
    )


def _claim(payload: dict[str, Any], name: str) -> Any:
    """The standard claim, or the namespaced custom claim an Auth0 Action adds to access tokens."""
    if name in payload:
        return payload[name]
    namespace = get_settings().auth0_role_namespace.rstrip("/")
    return payload.get(f"{namespace}/{name}") if namespace else None


def _roles(payload: dict[str, Any]) -> tuple[str, ...]:
    """The AIm roles an Auth0 Action put in the token (only strings; anything else is ignored)."""
    roles = _claim(payload, "roles")
    if not isinstance(roles, list):
        return ()
    return tuple(sorted({r.strip() for r in roles if isinstance(r, str) and r.strip()}))


def _verified_email(payload: dict[str, Any]) -> str | None:
    email = _claim(payload, "email")
    if not isinstance(email, str) or "@" not in email or _claim(payload, "email_verified") is not True:
        return None
    return email.strip().lower()


def local_claims() -> AuthClaims:
    """The development login (AUTH_MODE=local). Refused in production by api/deps.py."""
    settings = get_settings()
    return AuthClaims(
        sub=settings.local_user_sub or "local|developer",
        email=settings.local_user_email,
        name=pick_name(settings.local_user_name),
        roles=tuple(sorted(set(settings.local_user_roles))),
    )


def claims_from_header(authorization: str | None) -> AuthClaims:
    """Turn the Authorization header into claims, or explain why we can't."""
    settings = get_settings()
    bearer = authorization is not None and authorization.lower().startswith("bearer ")
    token = authorization.split(" ", 1)[1] if bearer and authorization else ""
    if token and demo.is_demo_token(token):  # "Explore a demo": only the demo secret checks it (core/demo.py)
        if not demo.verify(token, settings):
            raise UnauthorizedError("The demo has ended. Open it again from the start page.")
        return AuthClaims(sub=demo.DEMO_SUB, email=None, name=demo.DEMO_NAME, roles=(demo.DEMO_ROLE,))
    if settings.local_auth_allowed:
        return local_claims()
    if not token:
        raise UnauthorizedError("Sign in to continue.")
    return verify_token(token)
