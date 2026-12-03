"""
plan_change_routes.py — HTTP for re-plan proposals: look, approve, reject, undo. No business logic here.

Called by: the frontend (src/api/pilotApi.ts -> planChangesApi)
Calls:     services/replan_service.py
Tested in: tests/integration/test_replan_flow.py

  GET  /api/v1/plan-changes/{id}
  POST /api/v1/plan-changes/{id}/approve   apply the proposal (409 if the calendar changed since)
  POST /api/v1/plan-changes/{id}/reject    keep the calendar as it is
  POST /api/v1/plan-changes/{id}/undo      put every session back as it was
"""

import uuid

from fastapi import APIRouter, Depends

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.replan_schemas import PlanChangeOut
from app.services import replan_service

router = APIRouter(prefix="/plan-changes", tags=["plan changes"])


@router.get("/{change_id}", response_model=PlanChangeOut)
def read_change(change_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> PlanChangeOut:
    return replan_service.get_change(ctx, change_id)


@router.post("/{change_id}/approve", response_model=PlanChangeOut)
def approve(change_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> PlanChangeOut:
    return replan_service.approve(ctx, change_id)


@router.post("/{change_id}/reject", response_model=PlanChangeOut)
def reject(change_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> PlanChangeOut:
    return replan_service.reject(ctx, change_id)


@router.post("/{change_id}/undo", response_model=PlanChangeOut)
def undo(change_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> PlanChangeOut:
    return replan_service.undo(ctx, change_id)
