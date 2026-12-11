"""
export_repository.py — Reads everything the signed-in user owns, for "Export my data" on the You page.

Called by: services/export_service.py
Calls:     SQLAlchemy, models/*
Tested in: tests/integration/test_data_export.py

Row-level security already limits each query to rows the user may see; on top of that every query
keeps only rows the user OWNS (created_by / owner_id / user_id), so a teammate's shared goal or event
never lands in my export. Rows come back as plain dicts of column values; skills/data_export.py turns
them into JSON.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.models.chat import Chat
from app.models.document import Document
from app.models.event import Event
from app.models.goal import Goal, GoalAnswer
from app.models.step import Step
from app.models.user_fact import UserFact
from app.models.work_session import WorkSession

Row = dict[str, Any]


def _row(obj: object, skip: frozenset[str] = frozenset()) -> Row:
    return {c.key: getattr(obj, c.key) for c in inspect(obj).mapper.column_attrs if c.key not in skip}


def my_goals(db: Session, user_id: uuid.UUID) -> list[Row]:
    return [
        _row(g) for g in db.scalars(select(Goal).where(Goal.created_by == user_id).order_by(Goal.deadline))
    ]


def steps_of(db: Session, goal_ids: list[uuid.UUID]) -> list[Row]:
    if not goal_ids:
        return []
    query = select(Step).where(Step.goal_id.in_(goal_ids)).order_by(Step.goal_id, Step.position)
    return [_row(s) for s in db.scalars(query)]


def answers_of(db: Session, goal_ids: list[uuid.UUID]) -> list[Row]:
    if not goal_ids:
        return []
    return [_row(a) for a in db.scalars(select(GoalAnswer).where(GoalAnswer.goal_id.in_(goal_ids)))]


def my_sessions(db: Session, user_id: uuid.UUID) -> list[Row]:
    query = select(WorkSession).where(WorkSession.user_id == user_id).order_by(WorkSession.starts_at)
    return [_row(w) for w in db.scalars(query)]


def my_events(db: Session, user_id: uuid.UUID) -> list[Row]:
    query = select(Event).where(Event.owner_id == user_id).order_by(Event.starts_at)
    return [_row(e) for e in db.scalars(query)]


def my_facts(db: Session, user_id: uuid.UUID) -> list[Row]:
    query = select(UserFact).where(UserFact.user_id == user_id).order_by(UserFact.category, UserFact.key)
    return [_row(f) for f in db.scalars(query)]


def my_documents(db: Session, user_id: uuid.UUID) -> list[Row]:
    """The notes list only: title, file name, pages, size, dates. Never the storage key or the text."""
    query = select(Document).where(Document.owner_id == user_id).order_by(Document.title)
    return [_row(d, frozenset({"file_key"})) for d in db.scalars(query)]


def my_chats(db: Session, user_id: uuid.UUID) -> list[Row]:
    query = select(Chat).where(Chat.user_id == user_id).order_by(Chat.updated_at.desc())
    return [_row(c) for c in db.scalars(query)]
