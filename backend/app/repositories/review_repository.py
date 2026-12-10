"""
review_repository.py — Reads and writes `feedback` and `review_items` (migration 0015).

Called by: services/review_service.py
Calls:     models/feedback.py, the SECURITY DEFINER function app_queue_review()
Tested in: tests/integration/test_review_queue.py

Row-level security: a user adds and reads only their own feedback; only reviewers (app.roles, set
from the verified token) read the queue, add eval items or change a status. A user's 👎 and a
refusal category reach the queue through app_queue_review(), which checks the feedback is theirs.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import case, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.feedback import Feedback, ReviewItem

MAX_ITEMS = 100


def add_feedback(db: Session, feedback: Feedback) -> Feedback:
    db.add(feedback)
    db.flush()
    return feedback


def queue(
    db: Session, source: str, ref: str, feedback_id: uuid.UUID | None, category: str, summary: str
) -> None:
    db.execute(
        text("SELECT app_queue_review(:source, :ref, :feedback, :category, :summary)"),
        {"source": source, "ref": ref, "feedback": feedback_id, "category": category, "summary": summary},
    )


def add_eval_items(db: Session, rows: list[dict[str, str]]) -> None:
    """Failed evaluation items of a run, once each (ref = eval:<run>:<item id>)."""
    if rows:
        db.execute(insert(ReviewItem).values(rows).on_conflict_do_nothing(index_elements=["ref"]))


def list_items(db: Session, status: str | None) -> list[tuple[ReviewItem, Feedback | None]]:
    """Escalated first, then open, then resolved; newest first within each."""
    order = case({"escalated": 0, "open": 1}, value=ReviewItem.status, else_=2)
    query = (
        select(ReviewItem, Feedback)
        .outerjoin(Feedback, Feedback.id == ReviewItem.feedback_id)
        .order_by(order, ReviewItem.created_at.desc())
        .limit(MAX_ITEMS)
    )
    if status:
        query = query.where(ReviewItem.status == status)
    return [(item, fb) for item, fb in db.execute(query)]


def get_item(db: Session, item_id: uuid.UUID) -> ReviewItem | None:
    return db.get(ReviewItem, item_id)


def set_status(
    db: Session, item: ReviewItem, status: str, note: str, by: uuid.UUID, at: datetime
) -> ReviewItem:
    item.status, item.note, item.handled_by, item.updated_at = status, note, by, at
    db.flush()
    return item


def counts(db: Session) -> dict[str, int]:
    rows = db.execute(select(ReviewItem.status, text("count(*)")).group_by(ReviewItem.status))
    return {status: int(n) for status, n in rows}
