"""
Kept PDFs (R2) on a real database: upload stores the file at users/<id>/documents/<doc>.pdf, only
the owner gets a signed link (not a stranger, not even a teammate who can see the document), an R2
failure still saves the notes with a short note, older documents without a file still work,
deleting a document or the account deletes the files.

R2 is moto's in-memory S3 (no real bucket). The database part runs as `pilot_app` inside ONE
transaction rolled back at the end, with a fake embedder (no OpenAI). Skipped unless the database
is at the code's head migration (0009: documents.file_key); see tests/integration/db_target.py.
"""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime

import boto3
import pytest
from moto import mock_aws
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.errors import NoStoredFileError, NotFoundError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.integrations.object_storage import CLIENT_CONFIG, R2Storage, StorageError
from app.repositories import document_repository, user_repository
from app.schemas.me_schemas import AccountDeleteIn
from app.services import document_service, me_service, team_service
from tests.fakes.fake_embedder import FakeEmbedder
from tests.fakes.fake_pdf import make_pdf
from tests.integration.db_target import OWNER_URL, SKIP_REASON

DB_URL = OWNER_URL
pytestmark = pytest.mark.skipif(not DB_URL, reason=SKIP_REASON)
BUCKET = "aim-uploads"
PAGES = ["Page one: cells.", "Page two: enzymes lower activation energy.", "Page three: photosynthesis."]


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


@pytest.fixture()
def s3():
    with mock_aws():
        client = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="test",
            aws_secret_access_key="test",  # noqa: S106 (moto's fake credentials)
            config=CLIENT_CONFIG,
        )
        client.create_bucket(Bucket=BUCKET)
        yield client


def _keys(s3) -> list[str]:
    return sorted(o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET).get("Contents", []))


def _user(db: Session, name: str) -> UserContext:
    tag = uuid.uuid4().hex[:8]
    user_id = get_or_create_user_id(db, f"test|{name}-{tag}", f"{name}-{tag}@example.com", name.title())
    set_current_user(db, user_id)
    user = user_repository.get_user(db, user_id)
    assert user is not None
    user.terms_accepted_at = datetime.now(UTC)
    db.flush()
    return UserContext(db=db, user_id=user_id)


def _as(ctx: UserContext) -> UserContext:
    set_current_user(ctx.db, ctx.user_id)
    return ctx


def _opener(ctx: UserContext):
    @contextmanager
    def open_ctx():
        yield _as(ctx)

    return open_ctx


def _upload(ctx: UserContext, storage, name: str = "Biology_notes.pdf"):
    return document_service.upload(
        _opener(ctx), name, make_pdf(PAGES), embedder=lambda: FakeEmbedder(), storage=lambda: storage
    )


class NoMail:
    def send(self, to: str, subject: str, body: str) -> None:
        pass


class BrokenStorage:
    def put_pdf(self, key, data):
        raise StorageError("InternalError")

    def signed_url(self, key, filename, expires_in=300):
        raise StorageError("InternalError")

    def delete(self, key):
        raise StorageError("InternalError")

    def delete_prefix(self, prefix):
        raise StorageError("InternalError")


def test_upload_keeps_the_file_and_only_the_owner_gets_a_link(db, s3):
    store = R2Storage(s3, BUCKET)
    alice = _user(db, "alice")
    doc = _upload(alice, store)
    key = f"users/{alice.user_id}/documents/{doc.id}.pdf"
    assert doc.has_file is True and doc.note is None
    assert _keys(s3) == [key]
    assert s3.get_object(Bucket=BUCKET, Key=key)["Body"].read().startswith(b"%PDF")
    assert document_service.list_documents(_as(alice))[0].has_file is True

    link = document_service.file_url(_as(alice), doc.id, storage=lambda: store)
    assert key in link.url and link.expires_in == 300

    # A stranger: row-level security hides the document, and there is no link.
    bob = _user(db, "bob")
    with pytest.raises(NotFoundError):
        document_service.file_url(_as(bob), doc.id, storage=lambda: store)
    # Unknown ids are "not found" too.
    with pytest.raises(NotFoundError):
        document_service.file_url(_as(alice), uuid.uuid4(), storage=lambda: store)


def test_a_teammate_who_can_see_the_document_still_cannot_get_the_file(db, s3):
    store = R2Storage(s3, BUCKET)
    alice, bob = _user(db, "alice"), _user(db, "bob")
    team = team_service.create_team(_as(alice), "Study group")
    bobs_invite = _invite_for(db, bob)
    invite = team_service.invite(_as(alice), team.id, bobs_invite, NoMail())  # bob joins
    assert invite.link
    team_service.accept_invite(_as(bob), invite.link.rsplit("/", 1)[1])
    doc = _upload(alice, store)
    stored = document_repository.get_document(_as(alice).db, doc.id)
    assert stored is not None
    stored.space_id = team.id  # alice moves her notes into the team space
    db.flush()

    assert [d.id for d in document_service.list_documents(_as(bob))] == [doc.id]  # bob can see it
    with pytest.raises(NotFoundError):
        document_service.file_url(_as(bob), doc.id, storage=lambda: store)  # but never the file


def _invite_for(db: Session, ctx: UserContext):
    from app.schemas.team_schemas import InviteCreate

    user = user_repository.get_user(db, _as(ctx).user_id)  # read as bob: RLS shows only your own row
    assert user is not None and user.email
    return InviteCreate(email=user.email, role="member")


def test_r2_failing_still_saves_the_notes_with_a_short_note(db):
    carol = _user(db, "carol")
    doc = _upload(carol, BrokenStorage())
    assert doc.has_file is False
    assert doc.note == document_service.FILE_NOT_KEPT_NOTE
    assert doc.chunk_count == 3  # the notes themselves are saved and searchable
    with pytest.raises(NoStoredFileError):
        document_service.file_url(_as(carol), doc.id, storage=BrokenStorage)


def test_older_documents_without_a_file_still_work(db, s3):
    dave = _user(db, "dave")
    old = _upload(dave, None)  # R2 not configured: exactly as before
    assert old.has_file is False and old.note is None
    with pytest.raises(NoStoredFileError, match="no saved PDF"):
        document_service.file_url(_as(dave), old.id, storage=lambda: R2Storage(s3, BUCKET))
    with pytest.raises(NoStoredFileError):
        document_service.file_url(_as(dave), old.id, storage=lambda: None)
    document_service.delete_document(_as(dave), old.id, storage=lambda: R2Storage(s3, BUCKET))
    assert document_service.list_documents(_as(dave)) == []


def test_deleting_a_document_deletes_its_file(db, s3):
    store = R2Storage(s3, BUCKET)
    erin = _user(db, "erin")
    keep, drop = _upload(erin, store, "keep.pdf"), _upload(erin, store, "drop.pdf")
    document_service.delete_document(_as(erin), drop.id, storage=lambda: store)
    assert _keys(s3) == [f"users/{erin.user_id}/documents/{keep.id}.pdf"]


def test_a_failed_file_delete_never_blocks_deleting_the_document(db, s3):
    erin = _user(db, "erin")
    doc = _upload(erin, R2Storage(s3, BUCKET))
    document_service.delete_document(_as(erin), doc.id, storage=BrokenStorage)
    assert document_service.list_documents(_as(erin)) == []


def test_deleting_the_account_deletes_all_its_files_and_nobody_elses(db, s3):
    store = R2Storage(s3, BUCKET)
    frank, gina = _user(db, "frank"), _user(db, "gina")
    _upload(frank, store, "a.pdf")
    _upload(frank, store, "b.pdf")
    ginas = _upload(gina, store)
    me_service.delete_account(_as(frank), AccountDeleteIn(confirm="DELETE"), storage=lambda: store)
    assert _keys(s3) == [f"users/{gina.user_id}/documents/{ginas.id}.pdf"]
