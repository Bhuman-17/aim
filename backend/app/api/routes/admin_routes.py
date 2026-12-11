"""
admin_routes.py — Operations endpoints: the SLO report (role admin-aim) and the reviewers' queue
(reviewer-aim or admin-aim): 👎 feedback, Safety Gate refusals and failed eval items.

  GET  /api/v1/admin/slo-report                     {report: ... | null}
  GET  /api/v1/admin/review-queue?status=open|escalated|resolved
  POST /api/v1/admin/review-items/{id}/resolve    {note}  (an escalated item: admins only)
  POST /api/v1/admin/review-items/{id}/escalate   {note}

Called by: frontend Operations page (Admin, SLOs and Reviewer tabs)
Calls:     services/admin_service.py, services/review_service.py
Tested in: tests/unit/services/test_admin_service.py, tests/integration/test_review_queue.py,
           tests/unit/api/test_app_security.py (route list)
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.review_schemas import ReviewActionIn, ReviewItemOut, ReviewQueueOut
from app.services import admin_service, review_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/slo-report")
def slo_report(ctx: UserContext = Depends(get_user_context)) -> dict[str, Any]:
    """{"report": the latest SLO report, or null before the first run} (403 unless admin)."""
    return {"report": admin_service.latest_slo_report(ctx)}


@router.get("/review-queue", response_model=ReviewQueueOut)
def review_queue(status: str | None = None, ctx: UserContext = Depends(get_user_context)) -> ReviewQueueOut:
    """What reviewers look at (403 unless reviewer or admin)."""
    return review_service.review_queue(ctx, status)


@router.post("/review-items/{item_id}/resolve", response_model=ReviewItemOut)
def resolve(
    item_id: uuid.UUID, data: ReviewActionIn, ctx: UserContext = Depends(get_user_context)
) -> ReviewItemOut:
    return review_service.resolve(ctx, item_id, data)


@router.post("/review-items/{item_id}/escalate", response_model=ReviewItemOut)
def escalate(
    item_id: uuid.UUID, data: ReviewActionIn, ctx: UserContext = Depends(get_user_context)
) -> ReviewItemOut:
    return review_service.escalate(ctx, item_id, data)
