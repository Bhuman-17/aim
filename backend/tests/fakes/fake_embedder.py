"""
fake_embedder.py — A deterministic stand-in for rag/embedder.py's OpenAIEmbedder (no network, no cost).

Each word is hashed to one of the 1536 dimensions; the vector is normalised. Texts that share words
point the same way, so "meaning search" in tests behaves sensibly. Every call is recorded.
"""

from __future__ import annotations

import hashlib
import math
import re

DIM = 1536


def fake_vector(text: str) -> list[float]:
    vector = [0.0] * DIM
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        index = int(hashlib.md5(word.encode(), usedforsecurity=False).hexdigest(), 16) % DIM
        vector[index] += 1.0
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector] if any(vector) else [1.0 / math.sqrt(DIM)] * DIM


class FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [fake_vector(t) for t in texts]
