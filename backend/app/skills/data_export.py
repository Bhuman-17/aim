"""
data_export.py — Turns the user's rows into a ZIP of readable JSON files ("Export my data").

Called by: services/export_service.py
Calls:     nothing (pure: json, zipfile in memory)
Tested in: tests/unit/skills/test_data_export.py

Values that JSON can't hold (UUIDs, dates, times, decimals) become strings in ISO form. Files are
sorted and written with fixed timestamps so the same data always gives the same ZIP.
"""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from collections.abc import Mapping
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

FIXED_TIME = (2026, 1, 1, 0, 0, 0)  # ZIP entry timestamps: the export date lives in about.json instead

README = """AIm data export

about.json      when this export was made and what it holds
profile.json    your name, email, time zone and preferences
goals.json      your goals with their steps and your answers to the follow-up questions
calendar.json   your work sessions and your own calendar events
memory.json     what AIm remembers about you (the You page)
notes.json      the list of your uploaded notes (titles and page counts, not the files)
chats.json      your chat titles

All times are ISO 8601 with their UTC offset. Plans were AI-generated and may contain mistakes.
"""


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [to_jsonable(v) for v in value]
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    return value


def nest_goals(
    goals: list[dict[str, Any]], steps: list[dict[str, Any]], answers: list[dict[str, Any]]
) -> list[Any]:
    """Each goal carries its own steps (in order) and answers."""
    by_goal: dict[Any, dict[str, list[Any]]] = {g["id"]: {"steps": [], "answers": []} for g in goals}
    for step in steps:
        if step["goal_id"] in by_goal:
            by_goal[step["goal_id"]]["steps"].append(step)
    for answer in answers:
        if answer["goal_id"] in by_goal:
            by_goal[answer["goal_id"]]["answers"].append(answer)
    return [to_jsonable({**g, **by_goal[g["id"]]}) for g in goals]


def build_zip(files: Mapping[str, Any]) -> bytes:
    """files: name → any JSON-able value. Adds README.txt. Returns the ZIP bytes."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        entries = {
            "README.txt": README,
            **{n: json.dumps(to_jsonable(v), indent=2, ensure_ascii=False) for n, v in files.items()},
        }
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, entries[name])
    return buffer.getvalue()


def file_name(today: date) -> str:
    return f"aim-export-{today.isoformat()}.zip"
