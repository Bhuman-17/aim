"""
Big uploads stay small in memory without changing results (document_service.embed_compact,
document_repository.add_document): embeddings in groups, kept as 4-byte floats; rows inserted in
batches. The measurement itself: tests/perf/measure_upload_memory.py. No OpenAI, no database.
"""

import struct
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

from pgvector import Vector as PgVector

from app.core.user_context import UserContext
from app.models.document import Chunk, Document
from app.rag.chunker import chunk_pages
from app.rag.pdf_reader import read_pdf_pages
from app.repositories import document_repository
from app.services import document_service
from app.services.document_service import EMBED_GROUP, embed_compact
from tests.fakes.fake_embedder import FakeEmbedder, fake_vector
from tests.fakes.fake_pdf import make_pdf


def f32(x: float) -> float:
    return struct.unpack("f", struct.pack("f", x))[0]


def stored(value) -> list[float]:
    """What Postgres keeps for a bound value: the text pgvector sends, read back as 4-byte floats."""
    text = PgVector._to_db(value)
    assert text is not None
    return [f32(float(v)) for v in text.strip("[]").split(",")]


def test_groups_are_bounded_order_is_kept_and_every_number_is_the_same():
    texts = [f"chunk {n}: graphs and paging" for n in range(EMBED_GROUP * 2 + 17)]
    embedder = FakeEmbedder()
    vectors = embed_compact(embedder, texts)
    assert [len(call) for call in embedder.calls] == [EMBED_GROUP, EMBED_GROUP, 17]
    assert len(vectors) == len(texts)
    for text, vector in zip(texts[::97], vectors[::97], strict=True):
        assert stored(vector) == stored(fake_vector(text))  # what the database stores is identical
        assert vector.to_list() == [f32(x) for x in fake_vector(text)]


def test_the_wrong_number_of_vectors_is_still_refused():
    class Short:
        def embed(self, texts):
            return [fake_vector(t) for t in texts[:-1]]

    try:
        embed_compact(Short(), ["a", "b"])
    except RuntimeError as error:
        assert "wrong number" in str(error)
    else:
        raise AssertionError("expected a RuntimeError")


def test_an_upload_stores_the_same_chunks_as_before(monkeypatch):
    line = "dynamic programming over graphs, then paging and caches. "
    pages = [f"Page {n}. " + line * 60 for n in range(1, 151)]
    data = make_pdf(pages)
    kept: list[Chunk] = []

    def add_document(db, document, chunks):
        kept.extend(chunks)
        document.id, document.created_at = uuid.uuid4(), datetime.now(UTC)
        return document

    monkeypatch.setattr(document_service.document_repository, "add_document", add_document)
    target = SimpleNamespace(space_id=uuid.uuid4(), goal_id=None)
    monkeypatch.setattr(document_service, "_check_target", lambda ctx, goal: target)

    @contextmanager
    def open_ctx():
        yield UserContext(db=None, user_id=uuid.uuid4())  # type: ignore[arg-type]

    out = document_service.upload(open_ctx, "notes.pdf", data, embedder=FakeEmbedder)
    expected = chunk_pages(read_pdf_pages(data))  # what the old one-shot code stored
    assert out.chunk_count == len(expected) == len(kept) > EMBED_GROUP
    for row, piece in zip(kept, expected, strict=True):
        assert (row.page, row.position, row.text) == (piece.page, piece.position, piece.text)
        assert stored(row.embedding) == stored(fake_vector(piece.text))


def test_rows_are_inserted_in_batches():
    flushes: list[int] = []
    added: list[object] = []

    class Session:
        def add(self, obj):
            added.append(obj)

        def add_all(self, objs):
            added.extend(objs)

        def flush(self):
            flushes.append(len(added))

        def refresh(self, obj):
            pass

    document = Document(title="t", filename="t.pdf", page_count=1, size_bytes=1)
    document.id = uuid.uuid4()
    chunks = [Chunk(page=1, position=n, text="x", embedding=[0.0]) for n in range(1_201)]
    document_repository.add_document(Session(), document, chunks)  # type: ignore[arg-type]
    assert flushes == [1, 501, 1_001, 1_202]  # the document, then 500 + 500 + 201 rows
    assert all(chunk.document_id == document.id for chunk in chunks)
