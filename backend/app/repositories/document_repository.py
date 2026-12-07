"""
document_repository.py — All SQL about uploaded documents and their chunks, incl. the two searches.

Called by: services/document_service.py, rag/retriever.py
Calls:     SQLAlchemy, pgvector, models/document.py
Tested in: tests/integration/test_documents.py (real Postgres + pgvector, row-level security on)

Row-level security decides whose documents are visible; these queries never filter by user.
  keyword_search  Postgres full-text search on the generated tsvector, ranked by ts_rank_cd.
                  The question's words are OR-ed, so one matching word is enough to be a candidate.
  vector_search   nearest chunks by cosine distance (pgvector <=>, HNSW index).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document import Chunk, Document

MAX_QUERY_WORDS = 30


@dataclass(frozen=True)
class ChunkHit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page: int
    text: str


INSERT_BATCH = 500  # chunk rows per flush: building one INSERT for 17,000 rows at once costs memory


def add_document(db: Session, document: Document, chunks: list[Chunk]) -> Document:
    db.add(document)
    db.flush()
    for start in range(0, len(chunks), INSERT_BATCH):
        batch = chunks[start : start + INSERT_BATCH]
        for chunk in batch:
            chunk.document_id = document.id
        db.add_all(batch)
        db.flush()
    db.refresh(document)
    return document


def list_documents(db: Session) -> list[tuple[Document, int]]:
    """Every visible document with its number of chunks, newest first."""
    counts = select(Chunk.document_id, func.count().label("n")).group_by(Chunk.document_id).subquery()
    query = (
        select(Document, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.document_id == Document.id)
        .order_by(Document.created_at.desc())
    )
    return [(doc, int(n)) for doc, n in db.execute(query).all()]


def get_document(db: Session, document_id: uuid.UUID) -> Document | None:
    return db.get(Document, document_id)


def delete_document(db: Session, document: Document) -> None:
    db.delete(document)
    db.flush()


def or_tsquery_text(question: str) -> str:
    """'How do enzymes work?' -> 'how | do | enzymes | work' (to_tsquery then stems and drops stop words)."""
    words = re.findall(r"[^\W_]+", question.lower())[:MAX_QUERY_WORDS]
    return " | ".join(w for w in words if len(w) > 1)


def keyword_search(
    db: Session, question: str, limit: int, document_ids: list[uuid.UUID] | None = None
) -> list[uuid.UUID]:
    terms = or_tsquery_text(question)
    if not terms:
        return []
    tsquery = func.to_tsquery("english", terms)
    query = select(Chunk.id).where(Chunk.tsv.op("@@")(tsquery))
    if document_ids:
        query = query.where(Chunk.document_id.in_(document_ids))
    query = query.order_by(func.ts_rank_cd(Chunk.tsv, tsquery).desc(), Chunk.position).limit(limit)
    return list(db.scalars(query))


def vector_search(
    db: Session, vector: list[float], limit: int, document_ids: list[uuid.UUID] | None = None
) -> list[uuid.UUID]:
    query = select(Chunk.id)
    if document_ids:
        query = query.where(Chunk.document_id.in_(document_ids))
    query = query.order_by(Chunk.embedding.cosine_distance(vector), Chunk.position).limit(limit)
    return list(db.scalars(query))


def get_hits(db: Session, chunk_ids: list[uuid.UUID]) -> list[ChunkHit]:
    """The chunks with their document titles, in the order of `chunk_ids`."""
    if not chunk_ids:
        return []
    rows = db.execute(
        select(Chunk.id, Chunk.document_id, Document.title, Chunk.page, Chunk.text)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.id.in_(chunk_ids))
    ).all()
    by_id = {row[0]: ChunkHit(*row) for row in rows}
    return [by_id[i] for i in chunk_ids if i in by_id]
