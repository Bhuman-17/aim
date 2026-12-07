"""
pdf_reader.py — Turns an uploaded PDF into the text of each page (page 1 first).

Called by: services/document_service.py
Calls:     pypdf
Tested in: tests/unit/rag/test_pdf_reader.py (PDFs built in memory by tests/fakes/fake_pdf.py)

Only text PDFs work: a scanned PDF (pictures of pages) has no text layer and is refused with a
clear message rather than stored empty. Encrypted PDFs are refused too.
"""

from __future__ import annotations

import io
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_PAGES = 300


class UnreadablePdfError(ValueError):
    """The file isn't a PDF we can read; the message is safe to show to the user."""


def read_pdf_pages(data: bytes, max_pages: int = MAX_PAGES) -> list[str]:
    """The text of every page, whitespace tidied. Raises UnreadablePdfError with a friendly message."""
    if not data.startswith(b"%PDF"):
        raise UnreadablePdfError("That file isn't a PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UnreadablePdfError("That PDF is password-protected. Please upload an unlocked copy.")
        if len(reader.pages) > max_pages:
            raise UnreadablePdfError(
                f"That PDF has more than {max_pages} pages. Please upload a shorter part."
            )
        pages = [_tidy(page.extract_text() or "") for page in reader.pages]
    except UnreadablePdfError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as error:
        raise UnreadablePdfError("That PDF couldn't be read. Is the file complete?") from error
    if not any(pages):
        raise UnreadablePdfError("No text found in that PDF (scanned pages aren't supported yet).")
    return pages


def _tidy(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"-\n(?=\w)", "", text)  # words hyphenated across lines
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{2,}", "\n\n", text)
    return text.strip()
