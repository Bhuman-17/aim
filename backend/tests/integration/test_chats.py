"""
Past chats on a real database (migration 0016): recording a turn creates the chat with a tidy title,
the plan sets a better one, a rename wins over later plans, search finds words in titles and
messages, another user sees nothing, a thread id can't point at someone else, and delete removes it.

Runs as the `pilot_app` role with row-level security, inside ONE transaction that is rolled back at the
end, so nothing is left behind. Skipped when no database is configured.
"""

import uuid
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.repositories import chat_repository
from app.services import chat_history_service
from app.services.chat_history_service import Turn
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


def _user(db: Session) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|chats-{uuid.uuid4().hex[:8]}", None, "Asha")
    set_current_user(db, user_id)
    return UserContext(db=db, user_id=user_id)


def _opener(ctx: UserContext):
    @contextmanager
    def open_ctx():
        yield ctx

    return open_ctx


def test_record_title_rename_search_and_delete(db):
    ctx = _user(db)
    thread = f"{ctx.user_id}:{uuid.uuid4()}"
    first = Turn(first_message="plan a family trip to Dubai for 6 people")
    first.add("user", {"text": "plan a family trip to Dubai for 6 people"})
    first.add("questions", {"questions": [{"id": "dates", "text": "When?"}], "round": 1})
    chat_history_service.record(_opener(ctx), thread, first, {}, "plan a family trip to Dubai")
    [chat] = chat_history_service.list_chats(ctx)
    assert chat.title == "Plan a family trip to Dubai for 6 people"

    plan = Turn(plan_title="Dubai Family Trip")
    plan.add("answers", {"answers": {"dates": "25-31 Dec"}})
    plan.add("plan", {"title": "Dubai Family Trip", "steps": []})
    facts = {"start_date": "2026-12-25", "end_date": "2026-12-31"}
    chat_history_service.record(_opener(ctx), thread, plan, facts, "plan a family trip to Dubai")
    assert chat_history_service.get_title(ctx, thread) == "Dubai family trip, 25–31 Dec"
    kinds = [i.kind for i in chat_history_service.transcript(ctx, thread)]
    assert kinds == ["user", "questions", "answers", "plan"]

    chat_history_service.rename(ctx, thread, "  Our Dubai holiday ")
    again = Turn(plan_title="Something Else")
    again.add("plan", {"title": "Something Else"})
    chat_history_service.record(_opener(ctx), thread, again, facts, "")
    assert chat_history_service.get_title(ctx, thread) == "Our Dubai holiday"  # a rename wins

    assert [c.thread_id for c in chat_history_service.list_chats(ctx, "6 people")] == [thread]
    assert [c.thread_id for c in chat_history_service.list_chats(ctx, "holiday")] == [thread]
    assert chat_history_service.list_chats(ctx, "nothing like this") == []

    assert chat_history_service.delete(ctx, thread) is True
    assert chat_history_service.list_chats(ctx) == []
    assert chat_history_service.transcript(ctx, thread) == []


def test_another_user_sees_nothing_and_cannot_claim_a_thread(db):
    owner = _user(db)
    thread = f"{owner.user_id}:{uuid.uuid4()}"
    turn = Turn(first_message="Crack GATE")
    turn.add("user", {"text": "Crack GATE"})
    chat_history_service.record(_opener(owner), thread, turn, {}, "Crack GATE")

    other = _user(db)
    assert chat_history_service.list_chats(other) == []
    assert chat_history_service.transcript(other, thread) == []
    assert chat_history_service.delete(other, thread) is False
    with pytest.raises(chat_history_service.NotFoundError):
        chat_history_service.rename(other, thread, "mine now")

    # a row for someone else's thread id is refused by the CHECK, even for one's own user_id
    savepoint = db.begin_nested()
    with pytest.raises(DBAPIError):
        chat_repository.create_chat(db, thread, other.user_id, "Stolen", other.now())
    savepoint.rollback()

    set_current_user(db, owner.user_id)
    assert [c.thread_id for c in chat_history_service.list_chats(owner)] == [thread]
