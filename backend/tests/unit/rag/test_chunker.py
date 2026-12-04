"""Tests for rag/chunker.py: chunk size, page tags, overlap and a property test (no text lost)."""

import re

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.rag.chunker import MIN_CHARS, chunk_pages

SENTENCE = "Enzymes speed up reactions by lowering the activation energy. "


def test_short_pages_become_one_chunk_each_with_their_page():
    chunks = chunk_pages(
        ["Page one is about cells and their parts.", "Page two is about enzymes and energy."]
    )
    assert [(c.page, c.position) for c in chunks] == [(1, 0), (2, 1)]


def test_long_page_is_split_at_sentence_ends_with_overlap():
    page = SENTENCE * 60  # ~3,700 characters
    chunks = chunk_pages([page], target=1000, overlap=150)
    assert len(chunks) >= 4
    assert all(len(c.text) <= 1000 for c in chunks)
    assert all(c.text.endswith(".") for c in chunks[:-1])  # broke at a sentence end
    first_tail = chunks[0].text[-60:]
    assert any(word in chunks[1].text for word in first_tail.split()[-3:])  # overlap repeats a little


def test_blank_and_tiny_fragments_are_dropped_but_a_short_page_is_kept():
    chunks = chunk_pages(["", "Short page.", SENTENCE * 30 + " 7"])
    pages = [c.page for c in chunks]
    assert 1 not in pages  # blank page: nothing
    assert pages.count(2) == 1  # a short page is all it has, so it stays
    assert all(len(c.text) >= MIN_CHARS for c in chunks if c.page == 3)


def test_bad_overlap_is_rejected():
    with pytest.raises(ValueError):
        chunk_pages(["x"], target=100, overlap=60)


words = st.text(alphabet="abcdefghij", min_size=1, max_size=12)
page = st.lists(words, min_size=0, max_size=400).map(" ".join)


@settings(max_examples=150, deadline=None)
@given(st.lists(page, min_size=1, max_size=5))
def test_property_every_word_is_kept_on_its_own_page(pages):
    chunks = chunk_pages(pages, target=300, overlap=40)
    assert [c.position for c in chunks] == list(range(len(chunks)))
    for number, text in enumerate(pages, start=1):
        on_page = " ".join(c.text for c in chunks if c.page == number)
        page_words = re.findall(r"\S+", text)
        if sum(len(w) + 1 for w in page_words) >= MIN_CHARS:
            # every word of the page is in one of that page's chunks (except a tiny trailing fragment)
            missing = [w for w in page_words if w not in on_page]
            assert len(" ".join(missing)) < MIN_CHARS
    assert all(len(c.text) <= 300 for c in chunks)
