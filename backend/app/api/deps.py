"""
deps.py — Shared FastAPI dependencies: "who is asking" + their database session.

Called by: every route, via `ctx: UserContext = Depends(get_user_context)`
Calls:     core/security.py, db/session.py, repositories/user_repository.py
Tested in: tests/integration/test_auth.py

What happens on every request, in order:
  1. Read the Authorization header and verify the token (or use the local dev login).
  2. Open one database transaction.
  3. Find or create the AIm user for this login.
  4. Set app.user_id (and app.roles for reviewers/admins) so row-level security knows who is asking.
  5. Hand the route a UserContext. When the route returns, the transaction commits
     (or rolls back if anything raised).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import Header

from app.core import roles as aim_roles
from app.core.security import AuthClaims, claims_from_header
from app.core.user_context import UserContext
from app.db.session import get_or_create_user_id, open_session, set_current_roles, set_current_user
from app.repositories import user_repository


def get_claims(authorization: str | None = Header(default=None)) -> AuthClaims:
    """Step 1 only: who is signed in. Used by streaming routes, which open their own session."""
    return claims_from_header(authorization)


@contextmanager
def open_user_context(claims: AuthClaims) -> Iterator[UserContext]:
    """Steps 2-5: one transaction, with row-level security set for this user."""
    with open_session() as db:
        user_id = get_or_create_user_id(db, claims.sub, claims.email, claims.name)
        set_current_user(db, user_id)
        user = user_repository.get_user(db, user_id)
        timezone = user.timezone if user else "Asia/Kolkata"
        ctx = UserContext(db=db, user_id=user_id, timezone=timezone, roles=frozenset(claims.roles))
        granted = (["admin"] if aim_roles.is_admin(ctx) else []) + (
            ["reviewer"] if aim_roles.is_reviewer(ctx) else []
        )
        if granted:
            set_current_roles(db, granted)  # row-level security on the review queue (migration 0015)
        yield ctx


def get_user_context(authorization: str | None = Header(default=None)) -> Iterator[UserContext]:
    with open_user_context(claims_from_header(authorization)) as ctx:
        yield ctx
