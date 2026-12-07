"""Tests for rag/retriever.py with a fake repository: 24 candidates each, RRF, top 6, page tags kept."""

import uuid

from app.rag import retriever
from app.repositories.document_repository import ChunkHit

IDS = [uuid.UUID(int=i) for i in range(30)]
DOC = uuid.UUID(int=999)


def test_hybrid_search_fuses_both_lists_and_keeps_pages(monkeypatch):
    asked = {}

    def keyword(db, question, limit, document_ids=None):
        asked["keyword"] = (question, limit, document_ids)
        return IDS[:24]

    def vector(db, vec, limit, document_ids=None):
        asked["vector"] = (len(vec), limit, document_ids)
        return list(reversed(IDS[6:30]))

    def hits(db, chunk_ids):
        return [
            ChunkHit(i, DOC, "Biology notes", page=i.int % 7 + 1, text=f"chunk {i.int}") for i in chunk_ids
        ]

    monkeypatch.setattr(retriever.document_repository, "keyword_search", keyword)
    monkeypatch.setattr(retriever.document_repository, "vector_search", vector)
    monkeypatch.setattr(retriever.document_repository, "get_hits", hits)

    passages = retriever.retrieve(None, "what is an enzyme", [0.1] * 1536, [DOC])  # type: ignore[arg-type]
    assert asked["keyword"] == ("what is an enzyme", 24, [DOC])
    assert asked["vector"] == (1536, 24, [DOC])
    assert len(passages) == 6
    # chunks 6..23 are in both lists, so the top 6 all come from that overlap
    assert all(6 <= int(p.text.split()[1]) <= 23 for p in passages)
    assert all(p.page == int(p.text.split()[1]) % 7 + 1 for p in passages)  # page from the data
    assert [p.score for p in passages] == sorted((p.score for p in passages), reverse=True)
