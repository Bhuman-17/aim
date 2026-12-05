"""
team_repository.py — All SQL for Teams-lite: teams, members, invites, shared goals, workload, busy times.

Called by: services/team_service.py
Calls:     SQLAlchemy; database functions from migration 0005 (app_create_team, app_accept_invite,
           app_team_members, app_team_busy, app_space_role) and 0006 (app_unshare_goal,
           app_release_member, app_delete_team)
Tested in: tests/integration/test_teams.py, tests/integration/test_team_management.py

Row-level security does the filtering: a team's goals, steps and sessions are visible to its members;
invites only to its owner and leads. Teammates' people data and busy times come ONLY through the
SECURITY DEFINER functions, which return names/roles and busy times (no titles) respectively.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.goal import Goal
from app.models.invitation import Invitation
from app.models.space import Membership, Space, SpaceKind
from app.models.step import Step
from app.models.work_session import WorkSession


@dataclass(frozen=True)
class TeamRow:
    id: uuid.UUID
    name: str
    role: str
    member_count: int


@dataclass(frozen=True)
class MemberRow:
    user_id: uuid.UUID
    display_name: str | None
    email: str | None
    role: str


@dataclass(frozen=True)
class BusyRow:
    user_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    recurrence: str | None
    skipped_starts: list[datetime] | None
    source: str  # event | session


@dataclass(frozen=True)
class WorkloadRow:
    user_id: uuid.UUID | None  # None = unassigned steps
    steps: int
    estimate_minutes: int
    booked_minutes: int
    done_minutes: int


def create_team(db: Session, name: str) -> uuid.UUID:
    return db.execute(text("SELECT app_create_team(:name)"), {"name": name}).scalar_one()


def my_role(db: Session, space_id: uuid.UUID) -> str | None:
    return db.execute(text("SELECT app_space_role(:space)"), {"space": space_id}).scalar_one()


def list_teams(db: Session, user_id: uuid.UUID) -> list[TeamRow]:
    counts = select(Membership.space_id, func.count().label("n")).group_by(Membership.space_id).subquery()
    query = (
        select(Space.id, Space.name, Membership.role, counts.c.n)
        .join(Membership, (Membership.space_id == Space.id) & (Membership.user_id == user_id))
        .join(counts, counts.c.space_id == Space.id)
        .where(Space.kind == SpaceKind.TEAM)
        .order_by(Space.name)
    )
    return [TeamRow(*row) for row in db.execute(query).all()]


def get_team(db: Session, space_id: uuid.UUID) -> Space | None:
    return db.scalar(select(Space).where(Space.id == space_id, Space.kind == SpaceKind.TEAM))


def list_members(db: Session, space_id: uuid.UUID) -> list[MemberRow]:
    rows = db.execute(text("SELECT * FROM app_team_members(:space)"), {"space": space_id}).all()
    return [MemberRow(*row) for row in rows]


def get_membership(db: Session, space_id: uuid.UUID, user_id: uuid.UUID) -> Membership | None:
    return db.get(Membership, (space_id, user_id))


def delete_membership(db: Session, membership: Membership) -> None:
    db.delete(membership)
    db.flush()


def add_invitation(db: Session, invitation: Invitation) -> Invitation:
    db.add(invitation)
    db.flush()
    return invitation


def list_open_invitations(db: Session, space_id: uuid.UUID, now: datetime) -> list[Invitation]:
    query = (
        select(Invitation)
        .where(Invitation.space_id == space_id, Invitation.accepted_at.is_(None), Invitation.expires_at > now)
        .order_by(Invitation.created_at.desc())
    )
    return list(db.scalars(query))


def get_invitation(db: Session, invitation_id: uuid.UUID) -> Invitation | None:
    return db.get(Invitation, invitation_id)


def delete_invitation(db: Session, invitation: Invitation) -> None:
    db.delete(invitation)
    db.flush()


def accept_invitation(db: Session, token_hash: str) -> uuid.UUID:
    return db.execute(text("SELECT app_accept_invite(:hash)"), {"hash": token_hash}).scalar_one()


def team_busy(db: Session, space_id: uuid.UUID, start: datetime, end: datetime) -> list[BusyRow]:
    rows = db.execute(
        text("SELECT * FROM app_team_busy(:space, :start, :end)"),
        {"space": space_id, "start": start, "end": end},
    ).all()
    return [BusyRow(*row) for row in rows]


def list_goals(db: Session, space_id: uuid.UUID) -> list[Goal]:
    return list(db.scalars(select(Goal).where(Goal.space_id == space_id).order_by(Goal.deadline)))


def list_steps(db: Session, goal_ids: list[uuid.UUID]) -> list[Step]:
    if not goal_ids:
        return []
    return list(
        db.scalars(select(Step).where(Step.goal_id.in_(goal_ids)).order_by(Step.goal_id, Step.position))
    )


def get_step(db: Session, step_id: uuid.UUID) -> Step | None:
    return db.get(Step, step_id)


def future_planned_sessions(db: Session, step_id: uuid.UUID, after: datetime) -> list[WorkSession]:
    query = select(WorkSession).where(
        WorkSession.step_id == step_id, WorkSession.status == "planned", WorkSession.starts_at >= after
    )
    return list(db.scalars(query.order_by(WorkSession.starts_at)))


DONE = """CASE ws.status
    WHEN 'done' THEN COALESCE(
        ws.actual_minutes, round(extract(epoch FROM ws.ends_at - ws.starts_at) / 60)::int)
    WHEN 'partial' THEN COALESCE(ws.actual_minutes, 0) ELSE 0 END"""


def workload(db: Session, space_id: uuid.UUID, now: datetime) -> list[WorkloadRow]:
    """Per assignee (NULL = unassigned): steps, their estimate, minutes still booked, minutes done."""
    rows = db.execute(
        text(
            f"""
            WITH s AS (
                SELECT st.id, st.assignee_id, st.est_minutes
                FROM steps st JOIN goals g ON g.id = st.goal_id
                WHERE g.space_id = :space AND g.status IN ('planned', 'done')
            )
            SELECT s.assignee_id, count(DISTINCT s.id)::int,
                   COALESCE(sum(round(extract(epoch FROM ws.ends_at - ws.starts_at) / 60))
                            FILTER (WHERE ws.status = 'planned' AND ws.ends_at > :now), 0)::int,
                   COALESCE(sum({DONE}), 0)::int
            FROM s LEFT JOIN work_sessions ws ON ws.step_id = s.id
            GROUP BY s.assignee_id
            """
        ),
        {"space": space_id, "now": now},
    ).all()
    estimates = db.execute(
        text(
            """
            SELECT st.assignee_id, COALESCE(sum(st.est_minutes), 0)::int
            FROM steps st JOIN goals g ON g.id = st.goal_id
            WHERE g.space_id = :space AND g.status IN ('planned', 'done')
            GROUP BY st.assignee_id
            """
        ),
        {"space": space_id},
    ).all()
    estimate_by: dict[uuid.UUID | None, int] = {row[0]: row[1] for row in estimates}
    # Estimates are summed separately: joined to sessions, a step's estimate would count once per session.
    return [WorkloadRow(r[0], r[1], estimate_by.get(r[0], 0), r[2], r[3]) for r in rows]


# ---- Team management (migration 0006). SECURITY DEFINER functions: they check the caller's role
# again and move goals / sessions / events / notes back to their owners' personal spaces. ----


def unshare_goal(db: Session, goal_id: uuid.UUID) -> int:
    """Team owner only. Returns how many future sessions went back to the goal's creator."""
    return int(db.execute(text("SELECT app_unshare_goal(:goal)"), {"goal": goal_id}).scalar_one())


def release_member(db: Session, space_id: uuid.UUID, user_id: uuid.UUID) -> int:
    """Leave (yourself) or remove (owner / lead). Returns how many future sessions changed hands."""
    return int(
        db.execute(
            text("SELECT app_release_member(:space, :user)"), {"space": space_id, "user": user_id}
        ).scalar_one()
    )


def delete_team(db: Session, space_id: uuid.UUID) -> int:
    """Team owner only. Returns how many future sessions went back to the goals' creators."""
    return int(db.execute(text("SELECT app_delete_team(:space)"), {"space": space_id}).scalar_one())
