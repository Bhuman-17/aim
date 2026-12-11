"""
The shared trip-extras cache on a real database (migration 0022): a signed-in user adds an answer,
another user reads the same row (nothing in it is personal), "not found" (NULL) is kept as an answer,
and rows older than the caller's lifetime are ignored.

Runs as the `pilot_app` role with row-level security, inside ONE transaction that is rolled back at the
end, so nothing is left behind. Skipped when no database is configured.
"""

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.integrations.places import lookup_key
from app.services.trip_service import _DbLookups
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)

DUBAI = {"name": "Dubai", "lat": 25.07, "lon": 55.18, "country_code": "ae"}
DAY = 24 * 3600


@pytest.fixture()
def db():
    url = (OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def _user(db: Session, name: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|trip-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    return UserContext(db=db, user_id=user_id)


def test_answers_are_shared_kept_when_empty_and_expire(db):
    key = lookup_key("place", f"dubai {uuid.uuid4().hex}")
    first = _DbLookups(_user(db, "One"))
    assert first.get(key, DAY) == (False, None)
    first.put(key, "place", DUBAI)
    first.put(key, "place", DUBAI)  # an upsert, never a duplicate
    second = _DbLookups(_user(db, "Two"))
    assert second.get(key, DAY) == (True, DUBAI)
    assert second.get(key, 0) == (False, None)  # older than the caller's lifetime
    missing = lookup_key("place", f"nowhere {uuid.uuid4().hex}")
    second.put(missing, "place", None)
    assert second.get(missing, DAY) == (True, None)
    stored = db.execute(text("SELECT count(*) FROM lookup_cache WHERE value::text LIKE '%nowhere%'")).scalar()
    assert stored == 0  # only hashes and public answers are kept
