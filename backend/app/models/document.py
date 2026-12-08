"""
document.py — The `documents` and `chunks` tables: uploaded notes (PDFs) and their page-tagged pieces.

Called by: repositories/document_repository.py
Calls:     db/base.py, pgvector
Tested in: tests/integration/test_documents.py

A chunk is part of ONE page (never spans pages), so every answer can cite "p. N". `embedding` is a
1536-dimension vector (text-embedding-3-small); `tsv` is a tsvector the database generates from the
text (migration 0004), used for keyword search. Both are searched by rag/retriever.py.
"""

from __future__ import annotations

import uuid

from pgvector import Vector as PgVector
from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin

EMBED_DIM = 1536


class Document(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "documents"

    space_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("spaces.id", ondelete="CASCADE")
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str] = mapped_column(String(300))
    page_count: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    # R2 object key of the original PDF (0009); None = the file was not kept.
    file_key: Mapped[str | None] = mapped_column(String(300), default=None)


class Chunk(IdMixin, Base):
    __tablename__ = "chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE")
    )
    page: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    # Written as pgvector.Vector (4-byte floats, like the column) so a big upload stays small in memory.
    embedding: Mapped[list[float] | PgVector] = mapped_column(Vector(EMBED_DIM))
    tsv: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english'::regconfig, text)", persisted=True)
    )
