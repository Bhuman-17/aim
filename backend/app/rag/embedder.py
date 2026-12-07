"""
embedder.py — Turns text into vectors (text-embedding-3-small, 1536 numbers) for meaning search.

Called by: services/document_service.py (chunks on upload, the question on search)
Calls:     langchain-openai (OpenAIEmbeddings)
Tested in: tests/unit/services/test_document_service.py (with tests/fakes/fake_embedder.py)

Tests never call OpenAI: they pass a FakeEmbedder. Texts are sent in batches so one big PDF is a
handful of requests, not hundreds.
"""

from __future__ import annotations

from typing import Any, Protocol

BATCH_SIZE = 96


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAIEmbedder:
    def __init__(self, settings: Any) -> None:
        from langchain_openai import OpenAIEmbeddings

        self._client = OpenAIEmbeddings(
            model=settings.embedding_model,
            dimensions=settings.embed_dim,
            api_key=settings.openai_api_key,
            chunk_size=BATCH_SIZE,
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._client.embed_documents(texts)
