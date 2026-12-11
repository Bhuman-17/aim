"""
demo_repository.py — Clears the shared demo account's own rows before the demo is written again.

Called by: services/demo_service.py
Calls:     SQLAlchemy, models/*
Tested in: tests/integration/test_demo_seed.py

Runs as the demo user with row-level security on (never as the owner role): every DELETE is also
filtered by the demo user's id, so it can't reach anybody else's data even if a policy were wrong.
Steps and work sessions go with their goal (ON DELETE CASCADE); chat items go with their chat.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.chat import Chat
from app.models.event import Event
from app.models.goal import Goal
from app.models.user_fact import UserFact


def clear_own_rows(db: Session, user_id: uuid.UUID) -> None:
    db.execute(delete(Chat).where(Chat.user_id == user_id))
    db.execute(delete(UserFact).where(UserFact.user_id == user_id))
    db.execute(delete(Event).where(Event.owner_id == user_id))
    db.execute(delete(Goal).where(Goal.created_by == user_id))
    db.flush()
