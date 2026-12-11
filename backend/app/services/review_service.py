"""
review_service.py — 👍/👎 feedback, Safety Gate refusals and failed eval items in one reviewers' queue,
with Resolve and Escalate.

Called by: api/routes/feedback_routes.py (POST /feedback), api/routes/admin_routes.py (the queue,
           resolve, escalate), services/chat_service.py (log_refusal after a refused message)
Calls:     repositories/review_repository.py, services/admin_service.py (failed eval items), core/roles.py
Tested in: tests/integration/test_review_queue.py, tests/unit/services/test_review_service.py

Rules: anyone signed in may send feedback; a 👎 (with what the user chose to share) goes into the
queue. A refusal goes in as its category only ("refuse: exam_cheating"), with no text and no link to
the user. Reviewers see the queue; they resolve an open item or escalate it to the admins; only an
admin resolves an escalated item; a resolved item stays resolved.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from app.core import roles
from app.core.disclaimers import REFUSAL
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.user_context import UserContext
from app.models.feedback import Feedback
from app.repositories import review_repository
from app.schemas.review_schemas import (
    FeedbackIn,
    FeedbackOut,
    ReviewActionIn,
    ReviewItemOut,
    ReviewQueueOut,
)
from app.services import admin_service

STATUSES = ("open", "escalated", "resolved")


def submit_feedback(ctx: UserContext, data: FeedbackIn) -> FeedbackOut:
    feedback = review_repository.add_feedback(
        ctx.db,
        Feedback(
            user_id=ctx.user_id, kind=data.kind, rating=data.rating, excerpt=data.excerpt, note=data.note
        ),
    )
    if data.rating == "down":
        category = "refusal" if REFUSAL[:40] in data.excerpt else data.kind
        review_repository.queue(
            ctx.db, "feedback", f"feedback:{feedback.id}", feedback.id, category, data.excerpt
        )
    return FeedbackOut(id=feedback.id, rating=feedback.rating)


def log_refusal(ctx: UserContext, category: str | None) -> None:
    """A refused message, as its category only: no text, no user, no conversation."""
    review_repository.queue(
        ctx.db, "safety", f"safety:{uuid.uuid4()}", None, f"refuse: {category or 'other'}", ""
    )


def review_queue(
    ctx: UserContext, status: str | None = None, report: Path = admin_service.REPORT_FILE
) -> ReviewQueueOut:
    roles.require_reviewer(ctx)
    if status is not None and status not in STATUSES:
        raise NotFoundError("Review status")
    run, failed = admin_service.failed_eval_items(report, ctx.db)
    review_repository.add_eval_items(
        ctx.db,
        [
            {
                "source": "eval",
                "ref": f"eval:{run}:{item['id']}"[:160],
                "category": f"{item['id']}: {', '.join(c['check'] for c in item['checks']) or 'error'}"[:60],
                "summary": "\n".join(f"{c['check']}: {c['reason']}" for c in item["checks"])
                or str(item.get("error") or ""),
            }
            for item in failed
        ],
    )
    rows = review_repository.list_items(ctx.db, status)
    counts = review_repository.counts(ctx.db)
    return ReviewQueueOut(
        run=run,
        counts={s: counts.get(s, 0) for s in STATUSES},
        items=[
            ReviewItemOut(
                id=item.id,
                source=item.source,
                category=item.category,
                summary=item.summary,
                user_note=feedback.note if feedback else "",
                status=item.status,
                note=item.note,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
            for item, feedback in rows
        ],
    )


def resolve(ctx: UserContext, item_id: uuid.UUID, data: ReviewActionIn) -> ReviewItemOut:
    return _act(ctx, item_id, "resolved", data.note)


def escalate(ctx: UserContext, item_id: uuid.UUID, data: ReviewActionIn) -> ReviewItemOut:
    return _act(ctx, item_id, "escalated", data.note)


def _act(ctx: UserContext, item_id: uuid.UUID, status: str, note: str) -> ReviewItemOut:
    roles.require_reviewer(ctx)
    item = review_repository.get_item(ctx.db, item_id)
    if item is None:
        raise NotFoundError("Review item")
    if item.status == "resolved":
        raise ConflictError("This item is already resolved.")
    if status == "escalated" and item.status == "escalated":
        raise ConflictError("This item is already escalated.")
    if status == "resolved" and item.status == "escalated" and not roles.is_admin(ctx):
        raise ForbiddenError("Only an admin can resolve an escalated item.")
    item = review_repository.set_status(ctx.db, item, status, note.strip(), ctx.user_id, ctx.now())
    return ReviewItemOut(
        id=item.id,
        source=item.source,
        category=item.category,
        summary=item.summary,
        status=item.status,
        note=item.note,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )
