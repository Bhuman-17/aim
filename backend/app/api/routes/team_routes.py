"""
team_routes.py — HTTP endpoints for Teams-lite. No business logic here.

Called by: the frontend (src/api/teamsApi.ts)
Calls:     services/team_service.py, integrations/mailer.py (SMTP or HTTPS mailer, as a dependency)
Tested in: tests/integration/test_teams.py, tests/integration/test_team_management.py

  POST   /api/v1/teams                                create a team (you are the owner)
  GET    /api/v1/teams                                my teams
  GET    /api/v1/teams/{id}                           members, open invites (owner/lead), goals, workload
  DELETE /api/v1/teams/{id}                           delete the team (owner; goals go back to their creators)
  POST   /api/v1/teams/{id}/invites                   invite by email (sends the email)
  DELETE /api/v1/teams/{id}/invites/{invite_id}       cancel an invite
  POST   /api/v1/teams/invites/accept                 join with the token from the email link (in the body)
  PATCH  /api/v1/teams/{id}/members/{user_id}         change a role
  DELETE /api/v1/teams/{id}/members/{user_id}         remove someone, or leave (your own id)
  POST   /api/v1/teams/{id}/goals                     share one of my goals with the team
  DELETE /api/v1/teams/{id}/goals/{goal_id}           unshare (owner or the sharer; back to its creator)
  PATCH  /api/v1/teams/{id}/steps/{step_id}           assign a step (or unassign)
  GET    /api/v1/teams/{id}/free-slots?start&end&minutes   times when everyone is free
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from app.api.deps import get_user_context, teams_on
from app.core.config import get_settings
from app.core.user_context import UserContext
from app.integrations.mailer import Mailer, build_mailer
from app.schemas.team_schemas import (
    CommonSlotOut,
    GoalUnsharedOut,
    InviteAcceptedOut,
    InviteCreate,
    InviteOut,
    MemberOut,
    RoleUpdate,
    ShareGoalIn,
    StepAssignIn,
    StepAssignOut,
    TeamCreate,
    TeamDeletedOut,
    TeamDetailOut,
    TeamGoalOut,
    TeamOut,
)
from app.services import team_service

router = APIRouter(prefix="/teams", tags=["teams"], dependencies=[Depends(teams_on)])  # TEAMS_ENABLED


def get_mailer() -> Mailer:
    return build_mailer(get_settings())


class AcceptIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)


@router.post("", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
def create_team(data: TeamCreate, ctx: UserContext = Depends(get_user_context)) -> TeamOut:
    return team_service.create_team(ctx, data.name)


@router.get("", response_model=list[TeamOut])
def list_teams(ctx: UserContext = Depends(get_user_context)) -> list[TeamOut]:
    return team_service.list_teams(ctx)


@router.post("/invites/accept", response_model=InviteAcceptedOut)
def accept_invite(body: AcceptIn, ctx: UserContext = Depends(get_user_context)) -> InviteAcceptedOut:
    return team_service.accept_invite(ctx, body.token)


@router.get("/{team_id}", response_model=TeamDetailOut)
def read_team(team_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> TeamDetailOut:
    return team_service.get_team(ctx, team_id)


@router.delete("/{team_id}", response_model=TeamDeletedOut)
def delete_team(team_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> TeamDeletedOut:
    return team_service.delete_team(ctx, team_id)


@router.post("/{team_id}/invites", response_model=InviteOut, status_code=status.HTTP_201_CREATED)
def invite(
    team_id: uuid.UUID,
    data: InviteCreate,
    ctx: UserContext = Depends(get_user_context),
    mailer: Mailer = Depends(get_mailer),
) -> InviteOut:
    return team_service.invite(ctx, team_id, data, mailer)


@router.delete("/{team_id}/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_invite(
    team_id: uuid.UUID, invite_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)
) -> Response:
    team_service.cancel_invite(ctx, team_id, invite_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{team_id}/members/{user_id}", response_model=MemberOut)
def change_role(
    team_id: uuid.UUID, user_id: uuid.UUID, data: RoleUpdate, ctx: UserContext = Depends(get_user_context)
) -> MemberOut:
    return team_service.change_role(ctx, team_id, user_id, data.role)


@router.delete("/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    team_id: uuid.UUID, user_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)
) -> Response:
    team_service.remove_member(ctx, team_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{team_id}/goals", response_model=TeamGoalOut)
def share_goal(
    team_id: uuid.UUID, data: ShareGoalIn, ctx: UserContext = Depends(get_user_context)
) -> TeamGoalOut:
    return team_service.share_goal(ctx, team_id, data.goal_id)


@router.delete("/{team_id}/goals/{goal_id}", response_model=GoalUnsharedOut)
def unshare_goal(
    team_id: uuid.UUID, goal_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)
) -> GoalUnsharedOut:
    return team_service.unshare_goal(ctx, team_id, goal_id)


@router.patch("/{team_id}/steps/{step_id}", response_model=StepAssignOut)
def assign_step(
    team_id: uuid.UUID, step_id: uuid.UUID, data: StepAssignIn, ctx: UserContext = Depends(get_user_context)
) -> StepAssignOut:
    return team_service.assign_step(ctx, team_id, step_id, data.assignee_id)


@router.get("/{team_id}/free-slots", response_model=list[CommonSlotOut])
def free_slots(
    team_id: uuid.UUID,
    start: datetime,
    end: datetime,
    minutes: int = Query(default=30, ge=15, le=480),
    ctx: UserContext = Depends(get_user_context),
) -> list[CommonSlotOut]:
    return team_service.common_free_slots(ctx, team_id, start, end, minutes)
