"""
test_data_export.py — The export ZIP: readable JSON, steps nested under their goal, the same data
always gives the same bytes.

Called by: pytest
Calls:     skills/data_export.py
Tested in: this file
"""

import io
import json
import uuid
import zipfile
from datetime import UTC, date, datetime
from decimal import Decimal

from app.skills import data_export


def test_to_jsonable_turns_ids_dates_and_decimals_into_strings() -> None:
    gid = uuid.uuid4()
    when = datetime(2026, 12, 11, 9, 30, tzinfo=UTC)
    out = data_export.to_jsonable({"id": gid, "at": when, "money": Decimal("1.50"), "tags": (1, 2)})
    assert out == {"id": str(gid), "at": "2026-12-11T09:30:00+00:00", "money": "1.50", "tags": [1, 2]}


def test_steps_and_answers_sit_under_their_own_goal() -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    goals = [{"id": a, "title": "GATE"}, {"id": b, "title": "5K"}]
    steps = [{"goal_id": a, "position": 1, "title": "Maths"}, {"goal_id": b, "position": 1, "title": "Walk"}]
    answers = [{"goal_id": b, "question": "Days?", "answer": "3"}, {"goal_id": uuid.uuid4(), "question": "x"}]
    nested = data_export.nest_goals(goals, steps, answers)
    assert [s["title"] for s in nested[0]["steps"]] == ["Maths"]
    assert nested[0]["answers"] == []
    assert nested[1]["answers"][0]["answer"] == "3"
    assert nested[1]["id"] == str(b)


def test_zip_holds_readme_and_json_and_is_deterministic() -> None:
    files = {"memory.json": [{"key": "wake_time", "value": "6 am"}], "about.json": {"n": 1}}
    first = data_export.build_zip(files)
    assert first == data_export.build_zip(files)
    with zipfile.ZipFile(io.BytesIO(first)) as archive:
        assert archive.namelist() == ["README.txt", "about.json", "memory.json"]
        assert json.loads(archive.read("memory.json"))[0]["value"] == "6 am"
        assert "AI-generated" in archive.read("README.txt").decode()


def test_file_name_carries_the_date() -> None:
    assert data_export.file_name(date(2026, 12, 11)) == "aim-export-2026-12-11.zip"
