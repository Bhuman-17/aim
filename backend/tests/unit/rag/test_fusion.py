"""Tests for rag/fusion.py (Reciprocal Rank Fusion)."""

import pytest

from app.rag.fusion import RRF_K, reciprocal_rank_fusion


def test_item_found_by_both_searches_wins():
    keyword = ["a", "b", "c"]
    meaning = ["c", "d", "a"]
    fused = reciprocal_rank_fusion([keyword, meaning], top_n=4)
    assert [item for item, _ in fused][:2] == ["a", "c"]
    assert fused[0][1] == pytest.approx(1 / (RRF_K + 1) + 1 / (RRF_K + 3))


def test_top_n_and_empty_lists():
    assert reciprocal_rank_fusion([[], []], top_n=6) == []
    assert len(reciprocal_rank_fusion([list("abcdefgh")], top_n=6)) == 6


def test_duplicates_in_one_list_count_once_and_ties_keep_first_seen_order():
    fused = reciprocal_rank_fusion([["x", "x", "y"], ["y", "x"]], top_n=2)
    assert dict(fused)["x"] == pytest.approx(1 / (RRF_K + 1) + 1 / (RRF_K + 2))
    assert dict(fused)["y"] == pytest.approx(1 / (RRF_K + 3) + 1 / (RRF_K + 1))
    tie = reciprocal_rank_fusion([["p"], ["q"]], top_n=2)
    assert [item for item, _ in tie] == ["p", "q"]
