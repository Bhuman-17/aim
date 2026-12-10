"""
feedback_routes.py — 👍/👎 on a plan or an answer.

  POST /api/v1/feedback   {kind: plan|answer, rating: up|down, excerpt?, note?}
       A 👎 keeps the excerpt the user agreed to share and puts it in the reviewers' queue.

Called by: frontend components/chat/FeedbackButtons.tsx
Calls:     services/review_service.py
Tested in: tests/integration/test_review_queue.py, tests/unit/api/test_app_security.py (route list)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.review_schemas import FeedbackIn, FeedbackOut
from app.services import review_service

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
def send_feedback(data: FeedbackIn, ctx: UserContext = Depends(get_user_context)) -> FeedbackOut:
    return review_service.submit_feedback(ctx, data)
