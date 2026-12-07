"""
document_service.py — Upload, list and delete the user's notes (PDFs), and search them.

Called by: api/routes/document_routes.py, services/chat_service.py (NotesSearcher for the agents)
Calls:     rag/pdf_reader.py, rag/chunker.py, rag/embedder.py, rag/retriever.py,
           repositories/document_repository.py, repositories/goal_repository.py, services/space_access.py
Tested in: tests/unit/services/test_document_service.py, tests/integration/test_documents.py

Upload, step by step:
  1. A short transaction checks the user may write (consent accepted, the goal is theirs).
  2. With NO transaction open: read the PDF page by page, cut page-tagged chunks, embed them
     (the slow, paid part: one request per ~96 chunks, each counted by the cost guard,
     core/usage_limit.py; the whole upload is refused if today's calls can't cover it).
     Embeddings are fetched in groups and kept as 4-byte floats at once (embed_compact), so even a
     15 MB, 300-page text PDF fits in a 512 MB server.
  3. A second short transaction stores the document and its chunks.
Search embeds the question first, then opens a short transaction for the two SQL searches.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import PurePath

from pgvector import Vector as PgVector

from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError, ValidationFailedError
from app.core.usage_limit import get_budget
from app.core.user_context import UserContext
from app.models.document import Chunk, Document
from app.rag.chunker import chunk_pages
from app.rag.embedder import BATCH_SIZE, Embedder, OpenAIEmbedder
from app.rag.pdf_reader import UnreadablePdfError, read_pdf_pages
from app.rag.retriever import Passage, retrieve
from app.repositories import document_repository, goal_repository, user_repository
from app.schemas.document_schemas import DocumentOut
from app.services.space_access import resolve_writable_space

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
EMBED_GROUP = BATCH_SIZE * 5  # texts per embed() call: 5 requests' worth, so memory stays bounded
MAX_DOCUMENTS = 50  # per user, keeps storage and embedding costs bounded

OpenContext = Callable[[], AbstractContextManager[UserContext]]


@lru_cache
def default_embedder() -> Embedder:
    return OpenAIEmbedder(get_settings())


@dataclass(frozen=True)
class _Target:
    space_id: uuid.UUID
    goal_id: uuid.UUID | None


def upload(
    open_ctx: OpenContext,
    filename: str,
    data: bytes,
    goal_id: uuid.UUID | None = None,
    embedder: Callable[[], Embedder] = default_embedder,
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
    budget.charge(user_id, math.ceil(len(pieces) / BATCH_SIZE))  # one call per embeddings request
    vectors = embed_compact(embedder(), [p.text for p in pieces])
    name = PurePath(filename or "notes.pdf").name[:300] or "notes.pdf"
    with open_ctx() as ctx:  # 3. store it
        document = document_repository.add_document(
            ctx.db,
            Document(
                space_id=target.space_id,
                owner_id=ctx.user_id,
                goal_id=target.goal_id,
                title=_title(name),
                filename=name,
                page_count=len(pages),
                size_bytes=len(data),
            ),
            [
                Chunk(page=p.page, position=p.position, text=p.text, embedding=v)
                for p, v in zip(pieces, vectors, strict=True)
            ],
        )
        return _out(document, len(pieces))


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


def delete_document(ctx: UserContext, document_id: uuid.UUID) -> None:
    document = document_repository.get_document(ctx.db, document_id)
    if document is None:
        raise NotFoundError("Document")
    if document.owner_id != ctx.user_id:
        raise ForbiddenError("Only the person who uploaded it can delete it.")
    document_repository.delete_document(ctx.db, document)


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
    return _Target(resolve_writable_space(ctx, goal.space_id), goal.id)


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
    )
