"""
session.py — Database connections, and the one line that makes row-level security work.

Called by: api/deps.py (one database session per request)
Calls:     SQLAlchemy, Postgres
Tested in: tests/integration/test_row_level_security.py, tests/integration/test_email_sync.py

How row-level security (RLS) works in AIm:
  1. The app connects as `pilot_app`, a role that does NOT own the tables, so Postgres
     always applies the RLS policies to it (the policies live in alembic/versions/0001_...).
  2. At the start of every request's transaction we run
         SELECT set_config('app.user_id', '<the user id>', true)
     `true` means "only for this transaction", so it can never leak into another request.
  3. Every policy compares rows against that setting. Even if a route forgets a WHERE clause,
     Postgres itself hides other people's rows.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

import psycopg
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.connect_retry import connect_with_retry, ipv4_hostaddr

log = logging.getLogger(__name__)


@lru_cache
def get_engine() -> Engine:
    # pre_ping drops dead connections at checkout; recycle replaces them before Neon/managed Postgres
    # closes idle ones (~5 min), which otherwise shows up as "server closed the connection" mid-request.
    engine = create_engine(
        get_settings().db_url, pool_size=5, max_overflow=5, pool_pre_ping=True, pool_recycle=240
    )
    add_connect_retry(engine)
    return engine


def add_connect_retry(engine: Engine) -> None:
    """Retry a failed *connect* (Neon waking up, a one-off DNS failure), and with DB_FORCE_IPV4 connect
    over IPv4 (a network whose IPv6 is broken); see db/connect_retry.py."""

    force_ipv4 = get_settings().db_force_ipv4

    @event.listens_for(engine, "do_connect")
    def _connect(dialect: Any, conn_rec: Any, cargs: Any, cparams: Any) -> Any:
        params = ipv4_hostaddr(cparams) if force_ipv4 else cparams
        return connect_with_retry(
            lambda: dialect.loaded_dbapi.connect(*cargs, **params),
            retry_on=(psycopg.OperationalError,),
        )


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def set_current_user(db: Session, user_id: uuid.UUID) -> None:
    """Tell Postgres who is asking, for this transaction only."""
    db.execute(text("SELECT set_config('app.user_id', :user_id, true)"), {"user_id": str(user_id)})


def set_current_roles(db: Session, roles: list[str]) -> None:
    """Tell Postgres the caller's AIm roles ("reviewer", "admin"), for this transaction only. Only ever
    from the verified sign-in token (core/roles.py), like app.user_id; row-level security on the
    review queue reads it (migration 0015, app_is_reviewer())."""
    db.execute(text("SELECT set_config('app.roles', :roles, true)"), {"roles": ",".join(roles)})


def get_or_create_user_id(db: Session, sub: str, email: str | None, name: str | None) -> uuid.UUID:
    """
    Find (or create, on first sign-in) the AIm user for an Auth0 id, and keep their email current.
    This calls a SECURITY DEFINER function (app_sign_in, migration 0010), the one safe way to look
    up a user before we know who they are; it also creates their personal space and preferences.

    `email` must be None unless the token said email_verified is exactly true (core/security.py
    guarantees that). A verified email fills an empty or outdated one, unless another AIm user
    already has it: then nothing changes and we log it (the user id only, never the address).
    """
    row = db.execute(
        text("SELECT user_id, email_status FROM app_sign_in(:sub, :email, :name)"),
        {"sub": sub, "email": email, "name": name},
    ).one()
    user_id = row.user_id if isinstance(row.user_id, uuid.UUID) else uuid.UUID(str(row.user_id))
    if row.email_status == "taken":
        log.warning("Verified email not saved for user %s: another AIm user already has it.", user_id)
    elif row.email_status == "updated":
        log.info("Saved the verified email for user %s.", user_id)
    return user_id


@contextmanager
def open_session() -> Iterator[Session]:
    """One transaction: commit if everything worked, roll back if anything raised."""
    db = _session_factory()()
    try:
        with db.begin():
            yield db
    finally:
        db.close()
