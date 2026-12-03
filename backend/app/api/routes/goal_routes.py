"""
goal_routes.py — HTTP endpoints for goals. No business logic here.

Called by: the frontend (src/api/goalsApi.ts)
Calls:     services/goal_service.py
Tested in: tests/integration/test_goal_routes.py

  POST   /api/v1/goals             create a goal (Day 2: usually created through chat instead)
  GET    /api/v1/goals             list my goals and my teams' goals
  GET    /api/v1/goals/{goal_id}   one goal
  POST   /api/v1/goals/{goal_id}/archive
"""

import uuid

from fastapi import APIRouter, Depends, status

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.goal_schemas import GoalCreate, GoalOut
from app.services import goal_service

router = APIRouter(prefix="/goals", tags=["goals"])


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(data: GoalCreate, ctx: UserContext = Depends(get_user_context)) -> GoalOut:
    return goal_service.create_goal(ctx, data)


@router.get("", response_model=list[GoalOut])
def list_goals(ctx: UserContext = Depends(get_user_context)) -> list[GoalOut]:
    return goal_service.list_goals(ctx)


@router.get("/{goal_id}", response_model=GoalOut)
def read_goal(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> GoalOut:
    return goal_service.get_goal(ctx, goal_id)


@router.post("/{goal_id}/archive", response_model=GoalOut)
def archive_goal(goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> GoalOut:
    return goal_service.archive_goal(ctx, goal_id)
