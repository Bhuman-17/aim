"""
Notes (RAG) on a real database: upload a PDF -> page-tagged chunks with embeddings -> hybrid search
cites the right page; another user sees none of it (row-level security); delete removes the chunks.

Runs document_service as the `pilot_app` role, inside ONE transaction rolled back at the end, with
a fake embedder (no OpenAI). Skipped when no database is configured (tests/integration/db_target.py).
"""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.repositories import document_repository, user_repository
from app.services import document_service
from tests.fakes.fake_embedder import FakeEmbedder
from tests.fakes.fake_pdf import make_pdf
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)

PAGES = [
    "Chapter 1. Cells are the basic unit of life. The nucleus holds the DNA.",
    "Chapter 2. Enzymes are proteins that speed up chemical reactions by lowering activation energy.",
    "Chapter 3. Photosynthesis turns light, water and carbon dioxide into glucose and oxygen.",
]


@pytest.fixture()
def db():
    url = (DB_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def _user(db: Session, name: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|{name}-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    user = user_repository.get_user(db, user_id)
    assert user is not None
    user.terms_accepted_at = datetime.now(UTC)
    db.flush()
    return UserContext(db=db, user_id=user_id)


def _opener(ctx: UserContext):
    @contextmanager
    def open_ctx():
        set_current_user(ctx.db, ctx.user_id)  # same transaction, this user's view
        yield ctx

    return open_ctx


def test_upload_search_privacy_and_delete(db):
    alice = _user(db, "alice")
    embedder = FakeEmbedder()
    doc = document_service.upload(
        _opener(alice), "Biology_notes.pdf", make_pdf(PAGES), embedder=lambda: embedder
    )
    assert doc.title == "Biology notes" and doc.page_count == 3 and doc.chunk_count == 3
    assert len(embedder.calls) == 1 and len(embedder.calls[0]) == 3  # one batch for the whole file

    passages = document_service.search_notes(
        _opener(alice), "How do enzymes lower activation energy?", embedder=lambda: embedder
    )
    assert passages and passages[0].page == 2  # the page comes from the stored chunk
    assert passages[0].document_title == "Biology notes"
    assert len(passages) <= 6

    # Only the notes attached to a chat can be searched: another document id finds nothing.
    other = document_service.search_notes(
        _opener(alice), "enzymes", [uuid.uuid4()], embedder=lambda: embedder
    )
    assert other == []

    # Bob sees none of Alice's notes, by keyword or by meaning.
    bob = _user(db, "bob")
    assert document_service.list_documents(bob) == []
    assert document_service.search_notes(_opener(bob), "enzymes", embedder=lambda: embedder) == []
    with pytest.raises(NotFoundError):
        document_service.delete_document(bob, doc.id)

    # Alice deletes it: the chunks go with it.
    set_current_user(db, alice.user_id)
    document_service.delete_document(alice, doc.id)
    assert document_service.list_documents(alice) == []
    assert document_repository.keyword_search(db, "enzymes", 24) == []


def test_bad_files_are_refused_before_any_embedding(db):
    alice = _user(db, "carol")
    embedder = FakeEmbedder()
    with pytest.raises(ValidationFailedError, match="isn't a PDF"):
        document_service.upload(_opener(alice), "notes.txt", b"plain text", embedder=lambda: embedder)
    with pytest.raises(ValidationFailedError, match="No text found"):
        document_service.upload(_opener(alice), "scan.pdf", make_pdf(["", ""]), embedder=lambda: embedder)
    assert embedder.calls == []


def _running_goal(ctx: UserContext) -> uuid.UUID:
    from datetime import timedelta

    from app.models.goal import Goal
    from app.repositories import goal_repository
    from app.services.space_access import resolve_writable_space

    goal = Goal(
        space_id=resolve_writable_space(ctx, None),
        created_by=ctx.user_id,
        domain="fitness",
        plan_shape="routine",
        title="Run 5 km in 8 weeks",
        deadline=datetime.now(UTC) + timedelta(days=56),
    )
    return goal_repository.add_goal(ctx.db, goal).id


def _relevance(relevant: bool, about: str):
    from app.agents.schemas import UploadRelevance

    seen: list[tuple[str, str]] = []

    def judge(goal: str, title: str, text_: str) -> UploadRelevance:
        seen.append((goal, title))
        return UploadRelevance(relevant=relevant, about=about)

    return judge, seen


def test_a_file_that_does_not_belong_to_the_plan_goes_to_the_library_and_can_be_attached(db):
    dana = _user(db, "dana")
    goal_id = _running_goal(dana)
    judge, seen = _relevance(False, "notes on cell biology")
    doc = document_service.upload(
        _opener(dana), "Biology_notes.pdf", make_pdf(PAGES), goal_id, embedder=FakeEmbedder, relevance=judge
    )
    assert seen == [("Run 5 km in 8 weeks (fitness)", "Biology notes")]
    assert doc.goal_id is None  # kept, in the Library
    assert doc.relevance is not None and doc.relevance.relevant is False
    assert doc.relevance.about == "notes on cell biology" and doc.relevance.goal_id == goal_id
    assert doc.relevance.goal_title == "Run 5 km in 8 weeks"

    moved = document_service.attach_to_goal(dana, doc.id, goal_id)  # "Use it for this plan anyway"
    assert moved.goal_id == goal_id


def test_a_file_that_belongs_stays_on_the_plan_and_a_library_upload_is_not_judged(db):
    erin = _user(db, "erin")
    goal_id = _running_goal(erin)
    judge, seen = _relevance(True, "a couch to 5k plan")
    doc = document_service.upload(
        _opener(erin), "C25K.pdf", make_pdf(PAGES), goal_id, embedder=FakeEmbedder, relevance=judge
    )
    assert doc.goal_id == goal_id and doc.relevance is not None and doc.relevance.relevant
    library = document_service.upload(
        _opener(erin), "Other.pdf", make_pdf(PAGES), embedder=FakeEmbedder, relevance=judge
    )
    assert library.relevance is None and len(seen) == 1  # no plan, nothing to judge against

    frank = _user(db, "frank")  # someone else can't attach Erin's file, or attach to Erin's goal
    with pytest.raises(NotFoundError):
        document_service.attach_to_goal(frank, library.id, goal_id)
