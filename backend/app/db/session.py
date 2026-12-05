"""
session.py — Database connections, and the one line that makes row-level security work.

Called by: api/deps.py (one database session per request)
Calls:     SQLAlchemy, Postgres
Tested in: tests/integration/test_row_level_security.py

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

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

import psycopg
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.connect_retry import connect_with_retry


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
    """Retry a failed *connect* (Neon waking up, a one-off DNS failure); see db/connect_retry.py."""

    @event.listens_for(engine, "do_connect")
    def _connect(dialect: Any, conn_rec: Any, cargs: Any, cparams: Any) -> Any:
        return connect_with_retry(
            lambda: dialect.loaded_dbapi.connect(*cargs, **cparams),
            retry_on=(psycopg.OperationalError,),
        )


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def set_current_user(db: Session, user_id: uuid.UUID) -> None:
    """Tell Postgres who is asking, for this transaction only."""
    db.execute(text("SELECT set_config('app.user_id', :user_id, true)"), {"user_id": str(user_id)})


def get_or_create_user_id(db: Session, sub: str, email: str | None, name: str | None) -> uuid.UUID:
    """
    Find (or create, on first sign-in) the AIm user for an Auth0 id. This calls a
    SECURITY DEFINER function, the one safe way to look up a user before we know who they are;
    it also creates their personal space and default preferences.
    """
    row = db.execute(
        text("SELECT app_get_or_create_user(:sub, :email, :name)"),
        {"sub": sub, "email": email, "name": name},
    ).scalar_one()
    return row if isinstance(row, uuid.UUID) else uuid.UUID(str(row))


@contextmanager
def open_session() -> Iterator[Session]:
    """One transaction: commit if everything worked, roll back if anything raised."""
    db = _session_factory()()
    try:
        with db.begin():
            yield db
    finally:
        db.close()
