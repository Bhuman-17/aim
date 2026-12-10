"""
test_user_facts.py — The Memory Keeper's table on the real database (migration 0011):
  - one value per key: a new home city replaces the old one;
  - a user sees, changes and deletes only their own facts (row-level security);
  - a deleted fact is gone from the database.

Called by: pytest (integration; skipped without a database or before 0011 is applied)
Calls:     services/memory_service.py, repositories/fact_repository.py
Tested in: this file

Runs in one transaction as pilot_app (like the app), rolled back at the end. Every auth_sub starts
with "test|" for the leftover guard.
"""

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.repositories import fact_repository
from app.schemas.me_schemas import FactIn, FactUpdate
from app.services import memory_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)


@pytest.fixture()
def db():
    engine = create_engine((OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1))
    add_connect_retry(engine)
    with Session(engine) as session:
        at = session.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if (at or "") < "0011":
            pytest.skip("the database is not at migration 0011 yet")
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def user(db: Session, name: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|facts-{name}-{uuid.uuid4().hex[:8]}", None, name)
    return UserContext(db=db, user_id=user_id)


def as_(ctx: UserContext) -> UserContext:
    set_current_user(ctx.db, ctx.user_id)
    return ctx


def test_one_value_per_key_and_only_my_facts(db: Session) -> None:
    a, b = user(db, "a"), user(db, "b")
    memory_service.add_fact(as_(a), FactIn(key="home city", value="Pune", category="home"))
    memory_service.add_fact(as_(a), FactIn(key="home_city", value="Bangalore", category="home"))
    facts = memory_service.list_facts(as_(a))
    assert [(f.key, f.value) for f in facts] == [("home_city", "Bangalore")]

    assert memory_service.list_facts(as_(b)) == []  # B can't see A's facts
    with pytest.raises(NotFoundError):
        memory_service.update_fact(as_(b), facts[0].id, FactUpdate(value="Delhi"))
    with pytest.raises(NotFoundError):
        memory_service.delete_fact(as_(b), facts[0].id)
    assert memory_service.list_facts(as_(a))[0].value == "Bangalore"


def test_deleted_fact_is_gone_from_the_database(db: Session) -> None:
    a = user(db, "a")
    fact = memory_service.add_fact(as_(a), FactIn(key="home_city", value="Pune", category="home"))
    memory_service.delete_fact(as_(a), fact.id)
    assert fact_repository.list_facts(db) == []
    db.execute(text("RESET ROLE"))
    assert db.execute(text("SELECT count(*) FROM user_facts WHERE id = :id"), {"id": fact.id}).scalar() == 0


def test_rls_refuses_a_fact_for_someone_else(db: Session) -> None:
    a, b = user(db, "a"), user(db, "b")
    as_(a)
    with pytest.raises(Exception, match="row-level security"):
        fact_repository.upsert_fact(db, b.user_id, "home_city", "Pune", "home", "user")
        db.flush()
