"""
export_service.py — "Export my data": one ZIP with my goals, plans, calendar, memory, notes list and chats.

Called by: api/routes/me_routes.py (GET /api/v1/me/export)
Calls:     repositories/export_repository.py, repositories/user_repository.py, skills/data_export.py
Tested in: tests/integration/test_data_export.py, tests/unit/services/test_export_service.py
"""

from __future__ import annotations

from typing import Any

from app.core.errors import NotFoundError
from app.core.user_context import UserContext
from app.repositories import export_repository as rows
from app.repositories import user_repository
from app.schemas.me_schemas import PreferencesOut
from app.skills import data_export


def export_zip(ctx: UserContext) -> tuple[str, bytes]:
    """Returns (file name, ZIP bytes)."""
    db, me = ctx.db, ctx.user_id
    user = user_repository.get_user(db, me)
    if user is None:
        raise NotFoundError("User")
    preferences = user_repository.get_preferences(db, me)
    goals = rows.my_goals(db, me)
    goal_ids = [g["id"] for g in goals]
    sessions = rows.my_sessions(db, me)
    events = rows.my_events(db, me)
    facts = rows.my_facts(db, me)
    notes = rows.my_documents(db, me)
    chats = rows.my_chats(db, me)
    now = ctx.now()
    files: dict[str, Any] = {
        "about.json": {
            "exported_at": now,
            "counts": {
                "goals": len(goals),
                "work_sessions": len(sessions),
                "events": len(events),
                "memory_facts": len(facts),
                "notes": len(notes),
                "chats": len(chats),
            },
        },
        "profile.json": {
            "display_name": user.display_name,
            "email": user.email,
            "timezone": user.timezone,
            "terms_accepted_at": user.terms_accepted_at,
            "preferences": PreferencesOut.model_validate(preferences).model_dump() if preferences else {},
        },
        "goals.json": data_export.nest_goals(
            goals, rows.steps_of(db, goal_ids), rows.answers_of(db, goal_ids)
        ),
        "calendar.json": {"work_sessions": sessions, "events": events},
        "memory.json": facts,
        "notes.json": notes,
        "chats.json": chats,
    }
    return data_export.file_name(now.date()), data_export.build_zip(files)
