"""
fusion.py — Reciprocal Rank Fusion (RRF): merges several ranked lists into one.

Called by: rag/retriever.py
Calls:     nothing (pure)
Tested in: tests/unit/rag/test_fusion.py

Each list (keyword search, meaning search) gives every item it found a score of 1 / (k + rank),
rank counted from 1; an item's scores are added up across lists. An item found by BOTH searches
beats one found high by only one of them, and no score scale has to be compared between searches.
k = 60 is the value from the original RRF paper (Cormack et al., 2009).
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence

RRF_K = 60


def reciprocal_rank_fusion[T: Hashable](
    ranked_lists: Sequence[Sequence[T]], top_n: int, k: int = RRF_K
) -> list[tuple[T, float]]:
    """The top_n items by summed 1 / (k + rank), best first. Ties keep first-seen order."""
    scores: dict[T, float] = {}
    for ranked in ranked_lists:
        seen: set[T] = set()
        for rank, item in enumerate(ranked, start=1):
            if item in seen:  # a duplicate inside one list counts once, at its best rank
                continue
            seen.add(item)
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    order = {item: i for i, item in enumerate(scores)}
    best = sorted(scores.items(), key=lambda kv: (-kv[1], order[kv[0]]))
    return best[:top_n]
