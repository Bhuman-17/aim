"""
retriever.py — Finds the passages of the user's notes that best answer a question (hybrid search).

Called by: services/document_service.py (search_notes, used by the chat's research and notes nodes)
Calls:     repositories/document_repository.py (keyword + vector SQL), rag/fusion.py
Tested in: tests/unit/rag/test_retriever.py (fake repository), tests/integration/test_documents.py

    question --keyword search (tsvector)--> up to 24 chunk ids --+
             --meaning search (pgvector)--> up to 24 chunk ids --+--> RRF 1/(60+rank) --> top 6 passages

The question's embedding is computed by the caller BEFORE the database transaction opens, so no
transaction waits on the embeddings API. Row-level security limits both searches to documents
the user may see; `document_ids` narrows them further (e.g. the notes attached to this chat).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.rag.fusion import reciprocal_rank_fusion
from app.repositories import document_repository

CANDIDATES = 24
TOP_K = 6


@dataclass(frozen=True)
class Passage:
    document_id: str
    document_title: str
    page: int
    text: str
    score: float


def retrieve(
    db: Session,
    question: str,
    question_vector: list[float],
    document_ids: list[uuid.UUID] | None = None,
    candidates: int = CANDIDATES,
    top_k: int = TOP_K,
) -> list[Passage]:
    keyword = document_repository.keyword_search(db, question, candidates, document_ids)
    meaning = document_repository.vector_search(db, question_vector, candidates, document_ids)
    fused = reciprocal_rank_fusion([keyword, meaning], top_n=top_k)
    scores = dict(fused)
    hits = document_repository.get_hits(db, [chunk_id for chunk_id, _ in fused])
    return [
        Passage(str(h.document_id), h.document_title, h.page, h.text, round(scores[h.chunk_id], 6))
        for h in hits
    ]
