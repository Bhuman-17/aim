"""
goal_routes.py — HTTP endpoints for goals. No business logic here.

Called by: the frontend (src/api/goalsApi.ts)
Calls:     services/goal_service.py, services/trip_service.py
Tested in: tests/integration/test_goal_routes.py

  POST   /api/v1/goals             create a goal (Day 2: usually created through chat instead)
  GET    /api/v1/goals             list my goals and my teams' goals
  GET    /api/v1/goals/{goal_id}   one goal
  POST   /api/v1/goals/{goal_id}/archive
  POST   /api/v1/goals/{goal_id}/area     {area}: move my personal goal to another life area
  GET    /api/v1/goals/{goal_id}/steps        the plan's steps with sources (Goal page)
  GET    /api/v1/goals/{goal_id}/export.ics   my upcoming sessions as a calendar file (?reminder=15)
  POST   /api/v1/goals/{goal_id}/edits        preview a change to the plan (migration 0017)
  GET    /api/v1/goals/{goal_id}/revisions    the plan's changes, newest first
  GET    /api/v1/goals/{goal_id}/replans      re-plans that moved its sessions, newest first
  GET    /api/v1/goals/{goal_id}/trip         a trip's map pins, weather per day, local money (else null)
  POST   /api/v1/goal-revisions/{id}/approve | reject | undo
"""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.goal_schemas import GoalAreaIn, GoalCreate, GoalEditIn, GoalOut, GoalRevisionOut, GoalStepOut
from app.schemas.replan_schemas import PlanChangeOut
from app.schemas.trip_schemas import TripOut
from app.services import goal_edit_service, goal_service, replan_service, trip_service

router = APIRouter(prefix="/goals", tags=["goals"])
revisions_router = APIRouter(prefix="/goal-revisions", tags=["goals"])


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(data: GoalCreate, ctx: UserContext = Depends(get_user_context)) -> GoalOut:
    return goal_service.create_goal(ctx, data)


@router.get("", response_model=list[GoalOut])
def list_goals(ctx: UserContext = Depends(get_user_context)) -> list[GoalOut]:
    return goal_service.list_goals(ctx)


@router.get("/{goal_id}", response_model=GoalOut)
def read_goal(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> GoalOut:
    return goal_service.get_goal(ctx, goal_id)


@router.post("/{goal_id}/area", response_model=GoalOut)
def set_area(goal_id: uuid.UUID, data: GoalAreaIn, ctx: UserContext = Depends(get_user_context)) -> GoalOut:
    return goal_service.set_area(ctx, goal_id, data)


@router.post("/{goal_id}/archive", response_model=GoalOut)
def archive_goal(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> GoalOut:
    return goal_service.archive_goal(ctx, goal_id)


@router.get("/{goal_id}/steps", response_model=list[GoalStepOut])
def list_steps(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> list[GoalStepOut]:
    return goal_service.list_steps(ctx, goal_id)


@router.get("/{goal_id}/export.ics", response_class=Response)
def export_ics(
    goal_id: uuid.UUID, reminder: int = Query(0, ge=0, le=60), ctx: UserContext = Depends(get_user_context)
) -> Response:
    name, body = goal_service.export_ics(ctx, goal_id, reminder)
    return Response(
        content=body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post("/{goal_id}/edits", response_model=GoalRevisionOut, status_code=status.HTTP_201_CREATED)
def propose_edit(
    goal_id: uuid.UUID, data: GoalEditIn, ctx: UserContext = Depends(get_user_context)
) -> GoalRevisionOut:
    return goal_edit_service.propose(ctx, goal_id, data)


@router.get("/{goal_id}/replans", response_model=list[PlanChangeOut])
def list_replans(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> list[PlanChangeOut]:
    """Re-plans that moved this plan's sessions, newest first (the plan page's Changes tab)."""
    return replan_service.list_for_goal(ctx, goal_id)


@router.get("/{goal_id}/trip", response_model=TripOut | None)
def get_trip(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> TripOut | None:
    """Map pins, weather per day and the budget in local money for a travel plan; null for other plans."""
    return trip_service.trip_for(ctx, goal_id)


@router.get("/{goal_id}/revisions", response_model=list[GoalRevisionOut])
def list_revisions(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> list[GoalRevisionOut]:
    return goal_edit_service.list_revisions(ctx, goal_id)


@revisions_router.post("/{revision_id}/approve", response_model=GoalRevisionOut)
def approve_revision(revision_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> GoalRevisionOut:
    return goal_edit_service.approve(ctx, revision_id)


@revisions_router.post("/{revision_id}/reject", response_model=GoalRevisionOut)
def reject_revision(revision_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> GoalRevisionOut:
    return goal_edit_service.reject(ctx, revision_id)


@revisions_router.post("/{revision_id}/undo", response_model=GoalRevisionOut)
def undo_revision(revision_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> GoalRevisionOut:
    return goal_edit_service.undo(ctx, revision_id)
