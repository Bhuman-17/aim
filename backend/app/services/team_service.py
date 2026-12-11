"""
team_service.py — Teams-lite: create a team, invite by email, roles, shared goals with assigned steps,
common free slots (busy/free only), workload; and managing a team: leave, remove, unshare a goal,
delete the team (none of which deletes anyone's goal, steps or sessions).

Called by: api/routes/team_routes.py
Calls:     repositories/team_repository.py, repositories/goal_repository.py, integrations/mailer.py,
           skills/recurrence.py + skills/slot_finder.py (common free time),
           services/calendar_service.py (the caller's working hours), services/space_access.py
Tested in: tests/unit/services/test_team_service.py, tests/integration/test_teams.py,
           tests/integration/test_team_management.py

Roles: owner (created the team) > lead (invite, change roles, assign anyone) > member (plan in the
team, take an unassigned step) > viewer (read only). The database enforces the same membership
rules (migrations 0005, 0006); the checks here give clear messages. Leaving, removing, unsharing
and deleting run as SECURITY DEFINER functions (0006) because they move goals back into their
creators' personal spaces, which the caller can't otherwise write to.

Invites: a random token goes into the emailed link; only its SHA-256 hash is stored. If the email
can't be sent, the invite still exists and the inviter gets the link to share another way.
Assigning a step moves its FUTURE planned sessions to the assignee's calendar; sessions that now
overlap the assignee's busy time are counted (busy times come from app_team_busy: no titles).
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from urllib.parse import quote

from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.integrations.mailer import Mailer
from app.models.invitation import Invitation
from app.models.space import MemberRole
from app.repositories import goal_repository, team_repository
from app.schemas.team_schemas import (
    CommonSlotOut,
    GoalUnsharedOut,
    InviteAcceptedOut,
    InviteCreate,
    InviteOut,
    MemberOut,
    StepAssignOut,
    TeamDeletedOut,
    TeamDetailOut,
    TeamGoalOut,
    TeamOut,
    TeamStepOut,
    WorkloadOut,
)
from app.services import calendar_service
from app.skills.display_name import teammate_name
from app.skills.recurrence import expand_occurrences
from app.skills.slot_finder import find_free_slots
from app.skills.time_block import TimeBlock

logger = logging.getLogger(__name__)

INVITE_DAYS = 7
MAX_OPEN_INVITES = 20
MAX_TEAMS = 10
MAX_SLOT_DAYS = 14
MANAGE = {MemberRole.OWNER, MemberRole.LEAD}
WORK = {MemberRole.OWNER, MemberRole.LEAD, MemberRole.MEMBER}


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _role(ctx: UserContext, space_id: uuid.UUID) -> str:
    if team_repository.get_team(ctx.db, space_id) is None:
        raise NotFoundError("Team")
    role = team_repository.my_role(ctx.db, space_id)
    if role is None:
        raise NotFoundError("Team")  # same answer as "doesn't exist": nothing leaks
    return role


def create_team(ctx: UserContext, name: str) -> TeamOut:
    if len(team_repository.list_teams(ctx.db, ctx.user_id)) >= MAX_TEAMS:
        raise ValidationFailedError(f"You can be in up to {MAX_TEAMS} teams.")
    space_id = team_repository.create_team(ctx.db, name.strip())
    return TeamOut(id=space_id, name=name.strip(), role=MemberRole.OWNER, member_count=1)


def list_teams(ctx: UserContext) -> list[TeamOut]:
    return [
        TeamOut(id=t.id, name=t.name, role=t.role, member_count=t.member_count)
        for t in team_repository.list_teams(ctx.db, ctx.user_id)
    ]


def _name(display_name: str | None, email: str | None) -> str:
    """Never the email or a part of it (skills/display_name.py); the email is shown on its own line."""
    del email
    return teammate_name(display_name)


def get_team(ctx: UserContext, space_id: uuid.UUID) -> TeamDetailOut:
    role = _role(ctx, space_id)
    team = team_repository.get_team(ctx.db, space_id)
    assert team is not None
    members = team_repository.list_members(ctx.db, space_id)
    names = {m.user_id: _name(m.display_name, m.email) for m in members}
    goals = team_repository.list_goals(ctx.db, space_id)
    steps = team_repository.list_steps(ctx.db, [g.id for g in goals])
    invites = team_repository.list_open_invitations(ctx.db, space_id, ctx.now()) if role in MANAGE else []
    workload = team_repository.workload(ctx.db, space_id, ctx.now())
    return TeamDetailOut(
        id=team.id,
        name=team.name,
        my_role=role,
        members=[
            MemberOut(
                user_id=m.user_id,
                name=names[m.user_id],
                email=m.email,
                role=m.role,
                is_me=m.user_id == ctx.user_id,
            )
            for m in members
        ],
        invitations=[
            InviteOut(id=i.id, email=i.email, role=i.role, expires_at=i.expires_at) for i in invites
        ],
        goals=[
            TeamGoalOut(
                id=g.id,
                title=g.title,
                deadline=g.deadline,
                status=g.status,
                shared_by=g.created_by,
                steps=[
                    TeamStepOut(
                        id=s.id,
                        position=s.position,
                        title=s.title,
                        est_minutes=s.est_minutes,
                        assignee_id=s.assignee_id,
                    )
                    for s in steps
                    if s.goal_id == g.id
                ],
            )
            for g in goals
        ],
        workload=sorted(
            (
                WorkloadOut(
                    user_id=w.user_id,
                    name=names.get(w.user_id, "Not assigned") if w.user_id else "Not assigned",
                    steps=w.steps,
                    estimate_minutes=w.estimate_minutes,
                    booked_minutes=w.booked_minutes,
                    done_minutes=w.done_minutes,
                )
                for w in workload
            ),
            key=lambda w: (w.user_id is None, w.name.lower()),
        ),
    )


def invite(ctx: UserContext, space_id: uuid.UUID, data: InviteCreate, mailer: Mailer) -> InviteOut:
    role = _role(ctx, space_id)
    if role not in MANAGE:
        raise ForbiddenError("Only the team's owner or a lead can invite people.")
    if data.role == MemberRole.LEAD and role != MemberRole.OWNER:
        raise ForbiddenError("Only the owner can invite a lead.")
    members = team_repository.list_members(ctx.db, space_id)
    if any((m.email or "").lower() == data.email for m in members):
        raise ValidationFailedError("That person is already in the team.")
    if len(team_repository.list_open_invitations(ctx.db, space_id, ctx.now())) >= MAX_OPEN_INVITES:
        raise ValidationFailedError(f"Up to {MAX_OPEN_INVITES} open invites. Cancel one first.")

    token = secrets.token_urlsafe(32)
    invitation = team_repository.add_invitation(
        ctx.db,
        Invitation(
            space_id=space_id,
            email=data.email,
            role=data.role,
            token_hash=hash_token(token),
            invited_by=ctx.user_id,
            expires_at=ctx.now() + timedelta(days=INVITE_DAYS),
        ),
    )
    team = team_repository.get_team(ctx.db, space_id)
    inviter = next(
        (_name(m.display_name, m.email) for m in members if m.user_id == ctx.user_id), "A teammate"
    )
    link = f"{get_settings().frontend_url.rstrip('/')}/join/{quote(token)}"
    sent = True
    try:
        mailer.send(
            data.email,
            f"{inviter} invited you to {team.name if team else 'a team'} on AIm",
            invite_email(inviter, team.name if team else "a team", data.role, link),
        )
    except Exception as error:  # noqa: BLE001 - the invite stays; the inviter can share the link
        logger.warning("Invite email not sent (%s)", type(error).__name__)  # never the address
        sent = False
    return InviteOut(
        id=invitation.id,
        email=invitation.email,
        role=invitation.role,
        expires_at=invitation.expires_at,
        sent=sent,
        link=link,
    )


def invite_email(inviter: str, team: str, role: str, link: str) -> str:
    return (
        f'Hi,\n\n{inviter} invited you to join "{team}" on AIm as a {role}.\n\n'
        f"Join here (the link works for 7 days, with this email address):\n{link}\n\n"
        "In a team you share goals and see when everyone is free. Your own calendar stays private:\n"
        "teammates only see when you are busy, never what you are doing.\n\n"
        "If you weren't expecting this, you can ignore this email.\n\n— AIm"
    )


def cancel_invite(ctx: UserContext, space_id: uuid.UUID, invitation_id: uuid.UUID) -> None:
    if _role(ctx, space_id) not in MANAGE:
        raise ForbiddenError("Only the team's owner or a lead can cancel invites.")
    invitation = team_repository.get_invitation(ctx.db, invitation_id)
    if invitation is None or invitation.space_id != space_id:
        raise NotFoundError("Invite")
    team_repository.delete_invitation(ctx.db, invitation)


def accept_invite(ctx: UserContext, token: str) -> InviteAcceptedOut:
    try:
        with ctx.db.begin_nested():
            space_id = team_repository.accept_invitation(ctx.db, hash_token(token))
    except DBAPIError as error:
        code = getattr(error.orig, "sqlstate", None)
        if code == "42501":
            raise ForbiddenError(
                "This invite was sent to a different email. Sign in with that email."
            ) from error
        raise NotFoundError("Invite") from error
    team = team_repository.get_team(ctx.db, space_id)
    return InviteAcceptedOut(team_id=space_id, name=team.name if team else "Team")


def change_role(ctx: UserContext, space_id: uuid.UUID, user_id: uuid.UUID, new_role: str) -> MemberOut:
    role = _role(ctx, space_id)
    if role not in MANAGE:
        raise ForbiddenError("Only the team's owner or a lead can change roles.")
    if new_role == MemberRole.LEAD and role != MemberRole.OWNER:
        raise ForbiddenError("Only the owner can make someone a lead.")
    membership = team_repository.get_membership(ctx.db, space_id, user_id)
    if membership is None:
        raise NotFoundError("Member")
    if membership.role == MemberRole.OWNER:
        raise ForbiddenError("The owner's role can't be changed.")
    if membership.role == MemberRole.LEAD and role != MemberRole.OWNER:
        raise ForbiddenError("Only the owner can change a lead's role.")
    membership.role = new_role
    ctx.db.flush()
    member = next(m for m in team_repository.list_members(ctx.db, space_id) if m.user_id == user_id)
    return MemberOut(
        user_id=user_id,
        name=_name(member.display_name, member.email),
        email=member.email,
        role=new_role,
        is_me=user_id == ctx.user_id,
    )


def remove_member(ctx: UserContext, space_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Remove someone (owner / lead), or leave the team yourself. The owner can't be removed.
    Goals that person shared go back to them; their steps on the team's other goals are unassigned
    and their future sessions there go to each goal's creator (app_release_member, migration 0006)."""
    role = _role(ctx, space_id)
    membership = team_repository.get_membership(ctx.db, space_id, user_id)
    if membership is None:
        raise NotFoundError("Member")
    if membership.role == MemberRole.OWNER:
        raise ForbiddenError("The owner can't leave or be removed. Delete the team instead.")
    if user_id != ctx.user_id:
        if role not in MANAGE:
            raise ForbiddenError("Only the team's owner or a lead can remove people.")
        if membership.role == MemberRole.LEAD and role != MemberRole.OWNER:
            raise ForbiddenError("Only the owner can remove a lead.")
    _definer(ctx, lambda: team_repository.release_member(ctx.db, space_id, user_id), "Member")


def delete_team(ctx: UserContext, space_id: uuid.UUID) -> TeamDeletedOut:
    """Owner only. Every shared goal goes back to its creator (with its steps and sessions), every
    event and note to its owner's personal space; then invites, memberships and the team go."""
    if _role(ctx, space_id) != MemberRole.OWNER:
        raise ForbiddenError("Only the team's owner can delete the team.")
    moved = _definer(ctx, lambda: team_repository.delete_team(ctx.db, space_id), "Team")
    return TeamDeletedOut(team_id=space_id, moved_sessions=moved)


def unshare_goal(ctx: UserContext, space_id: uuid.UUID, goal_id: uuid.UUID) -> GoalUnsharedOut:
    """The owner, or the person who shared it (its creator). The goal goes back to the creator's
    personal space with its steps and sessions. Needs migration 0007 (app_unshare_goal allows the
    creator); the database function checks the same rule again."""
    role = _role(ctx, space_id)
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None or goal.space_id != space_id:
        raise NotFoundError("Goal")
    if role != MemberRole.OWNER and goal.created_by != ctx.user_id:
        raise ForbiddenError("Only the team's owner or the person who shared it can unshare a goal.")
    moved = _definer(ctx, lambda: team_repository.unshare_goal(ctx.db, goal_id), "Goal")
    return GoalUnsharedOut(goal_id=goal_id, moved_sessions=moved)


def _definer(ctx: UserContext, call: Callable[[], int], what: str) -> int:
    """Run a SECURITY DEFINER function in a savepoint; its own role check maps to 403, "not found" to 404."""
    try:
        with ctx.db.begin_nested():
            result = call()
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) == "42501":
            raise ForbiddenError("You can't do that in this team.") from error
        if getattr(error.orig, "sqlstate", None) == "P0002":
            raise NotFoundError(what) from error
        raise
    ctx.db.expire_all()  # the function moved rows behind the ORM's back
    return result


def share_goal(ctx: UserContext, space_id: uuid.UUID, goal_id: uuid.UUID) -> TeamGoalOut:
    """Move one of MY goals into the team, so its steps can be assigned."""
    if _role(ctx, space_id) not in WORK:
        raise ForbiddenError("Viewers can't add goals.")
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None or goal.created_by != ctx.user_id:
        raise NotFoundError("Goal")
    goal.space_id = space_id
    ctx.db.flush()
    steps = team_repository.list_steps(ctx.db, [goal.id])
    return TeamGoalOut(
        id=goal.id,
        title=goal.title,
        deadline=goal.deadline,
        status=goal.status,
        shared_by=goal.created_by,
        steps=[
            TeamStepOut(
                id=s.id,
                position=s.position,
                title=s.title,
                est_minutes=s.est_minutes,
                assignee_id=s.assignee_id,
            )
            for s in steps
        ],
    )


def assign_step(
    ctx: UserContext, space_id: uuid.UUID, step_id: uuid.UUID, assignee_id: uuid.UUID | None
) -> StepAssignOut:
    role = _role(ctx, space_id)
    step = team_repository.get_step(ctx.db, step_id)
    goal = goal_repository.get_goal(ctx.db, step.goal_id) if step else None
    if step is None or goal is None or goal.space_id != space_id:
        raise NotFoundError("Step")
    if role not in WORK:
        raise ForbiddenError("Viewers can't assign steps.")
    if role == MemberRole.MEMBER:
        mine_or_free = step.assignee_id in (None, ctx.user_id)
        if not mine_or_free or assignee_id not in (None, ctx.user_id):
            raise ForbiddenError("Members can take a free step for themselves; leads assign others.")
    if assignee_id is not None:
        membership = team_repository.get_membership(ctx.db, space_id, assignee_id)
        if membership is None:
            raise ValidationFailedError("That person isn't in this team.")
        if membership.role == MemberRole.VIEWER:
            raise ValidationFailedError("Viewers can't be given steps.")

    step.assignee_id = assignee_id
    moved: list = []
    if assignee_id is not None:
        moved = [
            s
            for s in team_repository.future_planned_sessions(ctx.db, step.id, ctx.now())
            if s.user_id != assignee_id
        ]
        for session in moved:
            session.user_id = assignee_id
    ctx.db.flush()
    clashes = _clashing(ctx, space_id, assignee_id, moved)
    return StepAssignOut(
        step_id=step.id, assignee_id=assignee_id, moved_sessions=len(moved), clashing_sessions=clashes
    )


def _clashing(ctx: UserContext, space_id: uuid.UUID, user_id: uuid.UUID | None, sessions: list) -> int:
    if user_id is None or not sessions:
        return 0
    start = min(s.starts_at for s in sessions)
    end = min(max(s.ends_at for s in sessions), start + timedelta(days=62))
    events = [b for b in _busy_blocks(ctx, space_id, start, end, only_events=True) if b[0] == user_id]
    return sum(1 for s in sessions if any(b[1].overlaps(TimeBlock(s.starts_at, s.ends_at)) for b in events))


def _busy_blocks(
    ctx: UserContext, space_id: uuid.UUID, start: datetime, end: datetime, only_events: bool = False
) -> list[tuple[uuid.UUID, TimeBlock]]:
    blocks: list[tuple[uuid.UUID, TimeBlock]] = []
    for row in team_repository.team_busy(ctx.db, space_id, start, end):
        if only_events and row.source != "event":
            continue
        first = TimeBlock(row.starts_at.astimezone(ctx.tz), row.ends_at.astimezone(ctx.tz))
        for block in expand_occurrences(first, row.recurrence, start, end, row.skipped_starts or ()):
            blocks.append((row.user_id, block))
    return blocks


def common_free_slots(
    ctx: UserContext, space_id: uuid.UUID, start: datetime, end: datetime, min_minutes: int = 30
) -> list[CommonSlotOut]:
    """Times when EVERY member is free (inside the caller's working hours). Busy/free only."""
    _role(ctx, space_id)
    if end <= start:
        raise ValidationFailedError("The end must be after the start.")
    if end - start > timedelta(days=MAX_SLOT_DAYS):
        raise ValidationFailedError(f"Look at up to {MAX_SLOT_DAYS} days at a time.")
    busy = [block for _, block in _busy_blocks(ctx, space_id, start, end)]
    slots = find_free_slots(
        busy=busy,
        window_start=start.astimezone(ctx.tz),
        window_end=end.astimezone(ctx.tz),
        day_window=calendar_service.day_window_for_user(ctx),
        now=ctx.now(),
        min_minutes=min_minutes,
    )
    return [CommonSlotOut(starts_at=s.start, ends_at=s.end, minutes=s.minutes) for s in slots]
