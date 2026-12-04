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
