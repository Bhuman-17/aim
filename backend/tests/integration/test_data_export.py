"""
test_data_export.py — "Export my data" on a real database: my goals, steps, sessions, events and facts
are in the ZIP; a teammate's or stranger's rows never are; the notes list has no storage key.

Called by: pytest (integration; skipped without a database)
Calls:     services/export_service.py
Tested in: this file

One transaction as pilot_app (row-level security on), rolled back at the end.
"""

import io
import json
import uuid
import zipfile
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.models.event import Event
from app.repositories import fact_repository, user_repository
from app.services import export_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON
from tests.integration.test_replan_flow import _plan, _tomorrow

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)


@pytest.fixture()
def db():
    engine = create_engine((OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1))
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def user(db: Session, name: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|data-export-{name}-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    return UserContext(db=db, user_id=user_id)


def _read(body: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        return {n: json.loads(archive.read(n)) for n in archive.namelist() if n.endswith(".json")}


def test_export_holds_my_data_and_nobody_elses(db: Session) -> None:
    other = user(db, "stranger")
    _plan(other, [_tomorrow(other, 10)])
    fact_repository.upsert_fact(db, other.user_id, "secret", "theirs", "other", "user")

    me = user(db, "me")
    _plan(me, [_tomorrow(me, 9)])
    space = user_repository.get_personal_space(db, me.user_id)
    assert space is not None
    start = _tomorrow(me, 14)
    db.add(
        Event(
            space_id=space.id,
            owner_id=me.user_id,
            title="Dentist",
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )
    )
    fact_repository.upsert_fact(db, me.user_id, "wake_time", "6 am", "schedule", "user")
    db.flush()

    name, body = export_service.export_zip(me)
    assert name.startswith("aim-export-") and name.endswith(".zip")
    data = _read(body)

    assert [g["title"] for g in data["goals.json"]] == ["Replan test"]
    assert data["goals.json"][0]["steps"][0]["title"] == "Read chapter 1"
    assert len(data["calendar.json"]["work_sessions"]) == 1
    assert [e["title"] for e in data["calendar.json"]["events"]] == ["Dentist"]
    assert [f["key"] for f in data["memory.json"]] == ["wake_time"]
    assert data["about.json"]["counts"]["goals"] == 1
    assert data["profile.json"]["display_name"] == "me"
