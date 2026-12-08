"""
document_schemas.py — The shapes of uploaded notes (documents) in the API.

Called by: api/routes/document_routes.py, services/document_service.py
Calls:     pydantic
Tested in: tests/unit/services/test_document_service.py
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    filename: str
    page_count: int
    size_bytes: int
    goal_id: uuid.UUID | None
    chunk_count: int
    created_at: datetime
    has_file: bool = False  # the original PDF is kept, so citations can open it
    note: str | None = None  # upload only: a short note when the file could not be kept


class DocumentFileOut(BaseModel):
    """A short-lived signed link to the user's own PDF (private bucket)."""

    url: str
    expires_in: int
