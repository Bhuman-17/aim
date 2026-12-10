"""
The shared Unsplash cache on a real database (migration 0018): a signed-in user can add and read
answers, another user reads the same row (nothing in it is personal), and only a hash is stored.

Runs as the `pilot_app` role with row-level security, inside ONE transaction that is rolled back at the
end, so nothing is left behind. Skipped when no database is configured.
"""

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.integrations.images import query_key
from app.repositories import photo_cache_repository
from app.services.plan_service import _DbPhotos
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)

PHOTO = {
    "url": "https://images.unsplash.com/photo-1",
    "alt": "Dubai skyline",
    "source": "unsplash",
    "credit_name": "A. Photographer",
    "credit_url": "https://unsplash.com/@a?utm_source=aim&utm_medium=referral",
    "fallback_url": None,
}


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
    user_id = get_or_create_user_id(db, f"test|photos-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    return UserContext(db=db, user_id=user_id)


def test_answers_are_shared_and_keyed_by_a_hash(db):
    key = query_key(f"dubai skyline {uuid.uuid4().hex}")
    first = _DbPhotos(_user(db, "One"))
    assert first.get(key) == (False, None)
    first.put(key, PHOTO)
    first.put(key, PHOTO)  # an upsert, never a duplicate
    second = _DbPhotos(_user(db, "Two"))
    assert second.get(key) == (True, PHOTO)
    none_key = query_key(f"nothing {uuid.uuid4().hex}")
    second.put(none_key, None)
    assert second.get(none_key) == (True, None)  # "no result" is remembered too
    row = photo_cache_repository.get(db, key)
    assert row is not None and len(row.query_hash) == 64
