"""Tests for rag/pdf_reader.py (PDFs built in memory by tests/fakes/fake_pdf.py)."""

import pytest

from app.rag.pdf_reader import UnreadablePdfError, read_pdf_pages
from tests.fakes.fake_pdf import make_pdf


def test_reads_each_page_in_order():
    pages = read_pdf_pages(
        make_pdf(["Photosynthesis uses light.", "Respiration releases energy.\nSecond line."])
    )
    assert len(pages) == 2
    assert "Photosynthesis uses light." in pages[0]
    assert "Respiration releases energy." in pages[1] and "Second line." in pages[1]


def test_not_a_pdf_is_refused_kindly():
    with pytest.raises(UnreadablePdfError, match="isn't a PDF"):
        read_pdf_pages(b"hello, I am a text file")


def test_broken_pdf_is_refused_kindly():
    with pytest.raises(UnreadablePdfError):
        read_pdf_pages(b"%PDF-1.4\nthis is not really a pdf")


def test_pdf_without_text_is_refused():
    with pytest.raises(UnreadablePdfError, match="No text found"):
        read_pdf_pages(make_pdf(["", ""]))


def test_too_many_pages_is_refused():
    with pytest.raises(UnreadablePdfError, match="more than 2 pages"):
        read_pdf_pages(make_pdf(["a", "b", "c"]), max_pages=2)
