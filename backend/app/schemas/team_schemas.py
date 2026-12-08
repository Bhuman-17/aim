"""
team_schemas.py — Teams-lite request and response shapes.

Called by: api/routes/team_routes.py, services/team_service.py
Calls:     pydantic
Tested in: tests/unit/services/test_team_service.py, tests/integration/test_teams.py

Teammates appear with name, email and role only. Their calendars appear only as free slots
everyone shares (CommonSlotOut) and as workload numbers: never their event titles.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
InviteRole = Literal["lead", "member", "viewer"]


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class TeamOut(BaseModel):
    id: uuid.UUID
    name: str
    role: str
    member_count: int


class MemberOut(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str | None
    role: str
    is_me: bool


class InviteCreate(BaseModel):
    email: str = Field(max_length=320)
    role: InviteRole = "member"

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL.match(value):
            raise ValueError("That doesn't look like an email address.")
        return value


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    expires_at: datetime
    sent: bool | None = None  # only on creation: did the email go out?
    link: str | None = None  # only on creation, for the inviter to share if the email didn't arrive


class InviteAcceptedOut(BaseModel):
    team_id: uuid.UUID
    name: str


class RoleUpdate(BaseModel):
    role: InviteRole


class ShareGoalIn(BaseModel):
    goal_id: uuid.UUID


class StepAssignIn(BaseModel):
    assignee_id: uuid.UUID | None


class StepAssignOut(BaseModel):
    step_id: uuid.UUID
    assignee_id: uuid.UUID | None
    moved_sessions: int
    clashing_sessions: int  # sessions now overlapping the assignee's busy time


class TeamStepOut(BaseModel):
    id: uuid.UUID
    position: int
    title: str
    est_minutes: int
    assignee_id: uuid.UUID | None


class TeamGoalOut(BaseModel):
    id: uuid.UUID
    title: str
    deadline: datetime
    status: str
    shared_by: uuid.UUID  # the goal's creator: they (or the owner) may unshare it
    steps: list[TeamStepOut]


class WorkloadOut(BaseModel):
    user_id: uuid.UUID | None  # None = not assigned yet
    name: str
    steps: int
    estimate_minutes: int
    booked_minutes: int
    done_minutes: int


class TeamDetailOut(BaseModel):
    id: uuid.UUID
    name: str
    my_role: str
    members: list[MemberOut]
    invitations: list[InviteOut]  # owners and leads only; empty for others
    goals: list[TeamGoalOut]
    workload: list[WorkloadOut]


class CommonSlotOut(BaseModel):
    starts_at: datetime
    ends_at: datetime
    minutes: int


class TeamDeletedOut(BaseModel):
    """After deleting a team: every shared goal went back to its creator, nothing was deleted."""

    team_id: uuid.UUID
    moved_sessions: int  # future sessions that went back to their goal's creator


class GoalUnsharedOut(BaseModel):
    goal_id: uuid.UUID
    moved_sessions: int
