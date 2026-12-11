"""
The name AIm calls a user, on a real database: an email saved as a name by an older sign-in is not
shown (the app asks instead), the name box saves a real name, and an email typed there is refused.

Runs me_service as the `pilot_app` role with row-level security, inside ONE transaction that is rolled
back at the end, so nothing is left behind. Skipped when no database is configured.
"""

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailedError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.schemas.me_schemas import ProfileUpdate
from app.services import me_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)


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


def _user(db: Session, name: str | None) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|name-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    return UserContext(db=db, user_id=user_id)


def test_an_email_saved_as_a_name_is_hidden_and_the_app_asks(db):
    ctx = _user(db, "asha+aim@example.com")  # what an older sign-in saved
    me = me_service.get_me(ctx)
    assert me.display_name is None and me.needs_name

    me = me_service.update_profile(ctx, ProfileUpdate(display_name="  Asha  "))
    assert me.display_name == "Asha" and not me.needs_name


def test_an_email_typed_as_the_name_is_refused(db):
    ctx = _user(db, "Ben")
    assert me_service.get_me(ctx).display_name == "Ben"
    with pytest.raises(ValidationFailedError):
        me_service.update_profile(ctx, ProfileUpdate(display_name="ben@example.com"))
    assert me_service.get_me(ctx).display_name == "Ben"
