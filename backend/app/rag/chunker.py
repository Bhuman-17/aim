"""
chunker.py — Splits page texts into ~1,000-character chunks that never cross a page boundary.

Called by: services/document_service.py
Calls:     nothing (pure)
Tested in: tests/unit/rag/test_chunker.py (incl. a property test: no text is lost, pages are right)

Why per page: every chunk keeps the page it came from, so an answer or a plan step can cite "p. N"
from data, never from the model. Chunks break at a paragraph or sentence end when one is near,
and the next chunk repeats a little of the previous one (overlap) so an idea cut in half is still
found whole in one of them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

TARGET_CHARS = 1000
OVERLAP_CHARS = 150
MIN_CHARS = 40  # shorter leftovers (a page number, a header) are not worth a chunk of their own


@dataclass(frozen=True)
class TextChunk:
    page: int  # 1-based
    position: int  # order in the document, from 0
    text: str


def chunk_pages(
    pages: list[str], target: int = TARGET_CHARS, overlap: int = OVERLAP_CHARS
) -> list[TextChunk]:
    if not 0 <= overlap < target // 2:
        raise ValueError("overlap must be smaller than half the target size")
    kept: list[tuple[int, str]] = []
    for page_number, text in enumerate(pages, start=1):
        pieces = _split(text.strip(), target, overlap)
        # a short piece is kept only when it is all the page has (a short page still gets found)
        kept.extend((page_number, p) for p in pieces if len(p) >= MIN_CHARS or len(pieces) == 1)
    return [TextChunk(page, position, text) for position, (page, text) in enumerate(kept)]


def _split(text: str, target: int, overlap: int) -> list[str]:
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + target, len(text))
        if end < len(text):
            end = _good_break(text, start, end)
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = _word_start(text, max(end - overlap, start + 1))
    return [p for p in pieces if p]


def _good_break(text: str, start: int, end: int) -> int:
    """The latest paragraph / sentence / word end in the second half of the window, else `end`."""
    half = start + (end - start) // 2
    window = text[half:end]
    for pattern in (r"\n\n", r"[.!?]\s", r"\s"):
        matches = list(re.finditer(pattern, window))
        if matches:
            return half + matches[-1].end()
    return end


def _word_start(text: str, index: int) -> int:
    """Move forward to the start of the next word, so an overlap never begins mid-word."""
    while 0 < index < len(text) and not text[index - 1].isspace():
        index += 1
    return index
