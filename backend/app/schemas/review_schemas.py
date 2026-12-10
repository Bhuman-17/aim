"""
review_schemas.py — 👍/👎 feedback and the reviewers' queue (API shapes).

Called by: api/routes/feedback_routes.py, api/routes/admin_routes.py, services/review_service.py
Calls:     pydantic
Tested in: tests/integration/test_review_queue.py, tests/unit/services/test_review_service.py
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class FeedbackIn(BaseModel):
    kind: Literal["plan", "answer"]
    rating: Literal["up", "down"]
    # Only kept with a 👎: what the user agreed to share (the plan, or their message and AIm's reply).
    excerpt: str = Field(default="", max_length=4000)
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def nothing_shared_with_a_thumbs_up(self) -> FeedbackIn:
        if self.rating == "up":
            self.excerpt, self.note = "", ""
        self.excerpt, self.note = self.excerpt.strip(), self.note.strip()
        return self


class FeedbackOut(BaseModel):
    id: uuid.UUID
    rating: str


class ReviewItemOut(BaseModel):
    id: uuid.UUID
    source: str  # feedback | safety | eval
    category: str  # plan | answer | refusal | "refuse: exam_cheating" | the failed eval checks
    summary: str  # the shared excerpt, or the eval reasons; empty for a refusal (never any text)
    user_note: str = ""  # what the user wrote with their 👎
    status: str  # open | escalated | resolved
    note: str  # the reviewer's note
    created_at: datetime
    updated_at: datetime


class ReviewQueueOut(BaseModel):
    run: str | None  # the eval run the eval items come from
    counts: dict[str, int]  # per status
    items: list[ReviewItemOut]


class ReviewActionIn(BaseModel):
    note: str = Field(default="", max_length=1000)
