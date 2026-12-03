"""
checkpointer.py — Conversation memory for LangGraph, stored in Postgres and private per user.

Called by: services/chat_service.py
Calls:     psycopg, langgraph-checkpoint-postgres, db/connect_retry.py
Tested in: tests/integration/test_row_level_security.py (test_chat_threads_are_private)

Each chat request opens its own connection as the app role (pilot_app, from DB_URL) and sets
app.user_id for the whole connection, so the row-level security policies from migration 0002
only let it read and write this user's threads. The tables come from that migration, so
PostgresSaver.setup() is never called (the app role could not create tables anyway).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row

from app.core.config import get_settings
from app.db.connect_retry import connect_with_retry


def psycopg_url(sqlalchemy_url: str) -> str:
    """'postgresql+psycopg://...' (SQLAlchemy) -> 'postgresql://...' (psycopg)."""
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://", 1)


@contextmanager
def user_checkpointer(user_id: uuid.UUID) -> Iterator[PostgresSaver]:
    url = psycopg_url(get_settings().db_url)
    conn: psycopg.Connection[Any] = connect_with_retry(
        lambda: psycopg.connect(url, autocommit=True, prepare_threshold=0, row_factory=dict_row),
        retry_on=(psycopg.OperationalError,),
    )
    try:
        conn.execute("SELECT set_config('app.user_id', %s, false)", (str(user_id),))
        yield PostgresSaver(conn)
    finally:
        conn.close()
