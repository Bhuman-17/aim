"""
document_service.py — Upload, list and delete the user's notes (PDFs), attach one to a plan, and search them.

Called by: api/routes/document_routes.py, services/chat_service.py (NotesSearcher for the agents)
Calls:     rag/pdf_reader.py, rag/chunker.py, rag/embedder.py, rag/retriever.py,
           repositories/document_repository.py, repositories/goal_repository.py, services/space_access.py,
           integrations/object_storage.py (R2, optional), agents/relevance_agent.py (upload to a plan)
Tested in: tests/unit/services/test_document_service.py, tests/unit/services/test_document_files.py,
           tests/integration/test_documents.py, tests/integration/test_document_files.py

Upload, step by step:
  1. A short transaction checks the user may write (consent accepted, the goal is theirs).
     Uploaded to a plan: one FAST model call (agents/relevance_agent.py) on the first pages; a file
     clearly about something else is kept in the Library instead, and `relevance` says so.
  2. With NO transaction open: read the PDF page by page, cut page-tagged chunks, embed them
     (the slow, paid part: one request per ~96 chunks, each counted by the cost guard,
     core/usage_limit.py; the whole upload is refused if today's calls can't cover it).
     Embeddings are fetched in groups and kept as 4-byte floats at once (embed_compact), so even a
     15 MB, 300-page text PDF fits in a 512 MB server.
  3. When R2 is configured, the original PDF is stored privately (object_storage.document_key). If
     R2 fails, the upload still succeeds without the file and the answer carries a short `note`.
  4. A second short transaction stores the document (with file_key when the file was kept) and its
     chunks. If that fails, the stored file is removed again.
Opening a PDF (file_url): only the document's owner gets a short-lived signed link; everyone else,
and any document without a kept file, gets "not found".
Deleting a document deletes its file (best effort: a leftover file is logged, never shown).
Search embeds the question first, then opens a short transaction for the two SQL searches.
"""

from __future__ import annotations

import logging
import math
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import PurePath
from typing import Any

from pgvector import Vector as PgVector

from app.agents import relevance_agent
from app.agents.schemas import UploadRelevance
from app.core.config import get_settings
from app.core.errors import ForbiddenError, NoStoredFileError, NotFoundError, ValidationFailedError
from app.core.usage_limit import get_budget
from app.core.user_context import UserContext
from app.integrations.object_storage import (
    SIGNED_URL_SECONDS,
    ObjectStorage,
    StorageError,
    document_key,
    get_object_storage,
)
from app.models.document import Chunk, Document
from app.rag.chunker import chunk_pages
from app.rag.embedder import BATCH_SIZE, Embedder, OpenAIEmbedder
from app.rag.pdf_reader import UnreadablePdfError, read_pdf_pages
from app.rag.retriever import Passage, retrieve
from app.repositories import document_repository, goal_repository, user_repository
from app.schemas.document_schemas import DocumentFileOut, DocumentOut, RelevanceOut
from app.services.space_access import resolve_writable_space

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
EMBED_GROUP = BATCH_SIZE * 5  # texts per embed() call: 5 requests' worth, so memory stays bounded
MAX_DOCUMENTS = 50  # per user, keeps storage and embedding costs bounded
FILE_NOT_KEPT_NOTE = (
    "Your notes were added, but the PDF itself couldn't be saved, so citations won't open it. "
    "Upload it again later if you want that."
)
NO_FILE_MESSAGE = "This document has no saved PDF to open (it was uploaded before files were kept)."

logger = logging.getLogger(__name__)
Storage = Callable[[], ObjectStorage | None]

OpenContext = Callable[[], AbstractContextManager[UserContext]]
# (plan "title (domain)", file title, file text) -> is the file about that plan? (agents/relevance_agent.py)
Relevance = Callable[[str, str, str], UploadRelevance]


@lru_cache
def default_embedder() -> Embedder:
    return OpenAIEmbedder(get_settings())


def default_relevance(goal: str, title: str, text: str) -> UploadRelevance:
    from app.services.chat_service import default_gateway  # the same metered OpenAI gateway as the chat

    return relevance_agent.judge(default_gateway(), goal, title, text)


@dataclass(frozen=True)
class _Target:
    space_id: uuid.UUID
    goal_id: uuid.UUID | None
    goal_title: str = ""
    goal_domain: str | None = None


def upload(
    open_ctx: OpenContext,
    filename: str,
    data: bytes,
    goal_id: uuid.UUID | None = None,
    embedder: Callable[[], Embedder] = default_embedder,
    storage: Storage = get_object_storage,
    relevance: Relevance = default_relevance,
) -> DocumentOut:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValidationFailedError(f"That file is over {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    with open_ctx() as ctx:  # 1. may this user upload here?
        target = _check_target(ctx, goal_id)
        user_id = ctx.user_id
    budget = get_budget()
    budget.check(user_id)  # the cost guard, before the PDF is even read
    try:  # 2. no transaction while reading and embedding
        pages = read_pdf_pages(data)
    except UnreadablePdfError as error:
        raise ValidationFailedError(str(error)) from error
    pieces = chunk_pages(pages)
    name = PurePath(filename or "notes.pdf").name[:300] or "notes.pdf"
    judged = _judge(relevance, target, _title(name), pages, budget, user_id)
    if judged is not None and not judged.relevant:  # kept, but in the Library; the user may attach it
        target = _Target(target.space_id, None)
    budget.charge(user_id, math.ceil(len(pieces) / BATCH_SIZE))  # one call per embeddings request
    vectors = embed_compact(embedder(), [p.text for p in pieces])
    document_id = uuid.uuid4()
    file_key, note = _keep_file(storage(), user_id, document_id, data)  # 3. the PDF itself, if R2 is set
    try:
        with open_ctx() as ctx:  # 4. store it
            document = document_repository.add_document(
                ctx.db,
                Document(
                    id=document_id,
                    space_id=target.space_id,
                    owner_id=ctx.user_id,
                    goal_id=target.goal_id,
                    title=_title(name),
                    filename=name,
                    page_count=len(pages),
                    size_bytes=len(data),
                    file_key=file_key,
                ),
                [
                    Chunk(page=p.page, position=p.position, text=p.text, embedding=v)
                    for p, v in zip(pieces, vectors, strict=True)
                ],
            )
            out = _out(document, len(pieces))
    except Exception:
        if file_key:
            _remove_file(storage(), file_key)
        raise
    return out.model_copy(update={"note": note, "relevance": judged})


def _judge(
    relevance: Relevance, target: _Target, title: str, pages: list[str], budget: Any, user_id: uuid.UUID
) -> RelevanceOut | None:
    """Uploaded to a plan: does the file belong to it? One FAST model call, counted by the cost guard.
    A failed check never blocks the upload: the file then stays where the user put it."""
    if target.goal_id is None:
        return None
    budget.charge(user_id, 1)
    goal = f"{target.goal_title} ({target.goal_domain})" if target.goal_domain else target.goal_title
    try:
        verdict = relevance(goal, title, " ".join(pages[:3]))
    except Exception as error:  # noqa: BLE001 - the check is a courtesy; the upload goes on
        logger.warning("Relevance check failed (%s)", type(error).__name__)
        return None
    return RelevanceOut(
        relevant=verdict.relevant,
        about=" ".join(verdict.about.split())[:80],
        goal_id=target.goal_id,
        goal_title=target.goal_title,
    )


def attach_to_goal(ctx: UserContext, document_id: uuid.UUID, goal_id: uuid.UUID) -> DocumentOut:
    """ "Use it for this plan anyway": the user's own file joins one of the plans they may edit."""
    document = document_repository.get_document(ctx.db, document_id)
    if document is None or document.owner_id != ctx.user_id:
        raise NotFoundError("Document")
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None:
        raise NotFoundError("Goal")
    document.space_id = resolve_writable_space(ctx, goal.space_id)
    document.goal_id = goal.id
    ctx.db.flush()
    counts = dict((d.id, n) for d, n in document_repository.list_documents(ctx.db))
    return _out(document, counts.get(document.id, 0))


def _keep_file(
    store: ObjectStorage | None, user_id: uuid.UUID, document_id: uuid.UUID, data: bytes
) -> tuple[str | None, str | None]:
    """(file_key, note): the key when the PDF was stored, else a note when R2 is set but failed."""
    if store is None:
        return None, None
    key = document_key(user_id, document_id)
    try:
        store.put_pdf(key, data)
    except StorageError as error:
        logger.warning("Keeping the uploaded PDF failed (%s); the notes are saved without it", error)
        return None, FILE_NOT_KEPT_NOTE
    return key, None


def _remove_file(store: ObjectStorage | None, key: str) -> None:
    if store is None:
        logger.warning("A stored PDF could not be deleted: file storage is not configured now")
        return
    try:
        store.delete(key)
    except StorageError as error:
        logger.warning("Deleting a stored PDF failed (%s); it is left in the bucket", error)


def embed_compact(embedder: Embedder, texts: list[str]) -> list[PgVector]:
    """Embed in groups of EMBED_GROUP texts and keep each vector as 4-byte floats straight away.

    A list of 1536 Python floats takes ~49 KB; pgvector's Vector keeps the same numbers in 6 KB, and
    the column stores 4-byte floats anyway, so the saved values are identical. For the worst 15 MB
    PDF (~17,000 chunks) this is the difference between ~1 GB and ~100 MB (docs/QA_STATUS.md)."""
    vectors: list[PgVector] = []
    for start in range(0, len(texts), EMBED_GROUP):
        group = texts[start : start + EMBED_GROUP]
        embedded = embedder.embed(group)
        if len(embedded) != len(group):
            raise RuntimeError("The embeddings service returned the wrong number of vectors")
        vectors.extend(PgVector(vector) for vector in embedded)
    return vectors


def list_documents(ctx: UserContext) -> list[DocumentOut]:
    return [_out(doc, n) for doc, n in document_repository.list_documents(ctx.db)]


def delete_document(ctx: UserContext, document_id: uuid.UUID, storage: Storage = get_object_storage) -> None:
    document = document_repository.get_document(ctx.db, document_id)
    if document is None:
        raise NotFoundError("Document")
    if document.owner_id != ctx.user_id:
        raise ForbiddenError("Only the person who uploaded it can delete it.")
    file_key = document.file_key
    document_repository.delete_document(ctx.db, document)
    if file_key:
        _remove_file(storage(), file_key)


def file_url(
    ctx: UserContext, document_id: uuid.UUID, storage: Storage = get_object_storage
) -> DocumentFileOut:
    """A short-lived signed link to the user's OWN PDF. Anyone else's document is "not found", even
    when row-level security lets them see it (a teammate's notes in a team space)."""
    document = document_repository.get_document(ctx.db, document_id)
    if document is None or document.owner_id != ctx.user_id:
        raise NotFoundError("Document")
    store = storage()
    if not document.file_key or store is None:
        raise NoStoredFileError(NO_FILE_MESSAGE)
    try:
        url = store.signed_url(document.file_key, document.filename, SIGNED_URL_SECONDS)
    except StorageError as error:
        logger.warning("Signing a PDF link failed (%s)", error)
        raise NoStoredFileError(NO_FILE_MESSAGE) from error
    return DocumentFileOut(url=url, expires_in=SIGNED_URL_SECONDS)


def search_notes(
    open_ctx: OpenContext,
    question: str,
    document_ids: list[uuid.UUID] | None = None,
    embedder: Callable[[], Embedder] = default_embedder,
) -> list[Passage]:
    if not question.strip():
        return []
    vector = embedder().embed([question])[0]  # before the transaction opens
    with open_ctx() as ctx:
        return retrieve(ctx.db, question, vector, document_ids)


class NotesSearcher:
    """What the agents use to read the user's notes (agents/common.py NotesSearch)."""

    def __init__(self, open_ctx: OpenContext, embedder: Callable[[], Embedder] = default_embedder) -> None:
        self._open_ctx = open_ctx
        self._embedder = embedder

    def search(self, question: str, document_ids: list[str] | None = None) -> list[Passage]:
        ids = [uuid.UUID(i) for i in document_ids] if document_ids else None
        return search_notes(self._open_ctx, question, ids, self._embedder)

    def has_notes(self) -> bool:
        with self._open_ctx() as ctx:
            return bool(document_repository.list_documents(ctx.db))

    def titles(self) -> list[str]:
        with self._open_ctx() as ctx:
            return [d.title for d, _ in document_repository.list_documents(ctx.db)]


def _check_target(ctx: UserContext, goal_id: uuid.UUID | None) -> _Target:
    user = user_repository.get_user(ctx.db, ctx.user_id)
    if user is None or user.terms_accepted_at is None:
        raise ForbiddenError("Please read and accept how AIm works first.")
    if len(document_repository.list_documents(ctx.db)) >= MAX_DOCUMENTS:
        raise ValidationFailedError(f"You can keep up to {MAX_DOCUMENTS} documents. Delete one first.")
    if goal_id is None:
        return _Target(resolve_writable_space(ctx, None), None)
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None:
        raise NotFoundError("Goal")
    return _Target(resolve_writable_space(ctx, goal.space_id), goal.id, goal.title, goal.domain)


def _title(filename: str) -> str:
    stem = PurePath(filename).stem.replace("_", " ").replace("-", " ").strip()
    return (stem or "Notes")[:300]


def _out(document: Document, chunk_count: int) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        title=document.title,
        filename=document.filename,
        page_count=document.page_count,
        size_bytes=document.size_bytes,
        goal_id=document.goal_id,
        chunk_count=chunk_count,
        created_at=document.created_at,
        has_file=bool(document.file_key),
    )
