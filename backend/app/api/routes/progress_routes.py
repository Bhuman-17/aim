"""
progress_routes.py — HTTP endpoint for the Progress screen. No business logic here.

Called by: the frontend (src/api/pilotApi.ts progressApi)
Calls:     services/progress_service.py, services/insights_service.py
Tested in: tests/integration/test_progress.py

  GET  /api/v1/progress              every planned goal: cards, burndown vs ideal, planned vs actual, steps
  POST /api/v1/progress/ask          "How much did I study last week?" -> Insights agent (guarded)
"""

import uuid
from functools import partial

from fastapi import APIRouter, Depends

from app.api.deps import get_claims, get_user_context, open_user_context
from app.core.security import AuthClaims
from app.core.user_context import UserContext
from app.schemas.progress_schemas import InsightAnswerOut, InsightQuestionIn, ProgressOut
from app.schemas.replan_schemas import PlanChangeOut
from app.services import insights_service, progress_service

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("", response_model=ProgressOut)
def read_progress(ctx: UserContext = Depends(get_user_context)) -> ProgressOut:
    return progress_service.get_progress(ctx)


@router.post("/balance-fix", response_model=PlanChangeOut | None)
def balance_fix(ctx: UserContext = Depends(get_user_context)) -> PlanChangeOut | None:
    """The life-balance warning's "Preview": a proposed change (or null when nothing can move)."""
    return progress_service.fix_balance(ctx)


@router.post("/goals/{goal_id}/catch-up", response_model=PlanChangeOut | None)
def catch_up(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> PlanChangeOut | None:
    """Insights' "Preview a catch-up" for one plan: a proposed change (or null when nothing can move)."""
    return progress_service.catch_up(ctx, goal_id)


@router.post("/ask", response_model=InsightAnswerOut)
def ask(body: InsightQuestionIn, claims: AuthClaims = Depends(get_claims)) -> InsightAnswerOut:
    # No request-wide transaction: the service opens short ones, never while the model runs.
    answer = insights_service.ask(partial(open_user_context, claims), body.question)
    return InsightAnswerOut(answer=answer)
