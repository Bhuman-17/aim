"""
goal_service.py — Business logic for goals: create, list, read, archive.

Called by: api/routes/goal_routes.py (Day 1), agents/curriculum_agent.py (Day 2)
Calls:     repositories/goal_repository.py, repositories/step_repository.py,
           repositories/work_session_repository.py, services/space_access.py,
           skills/priority_score.py, skills/ics_export.py
Tested in: tests/unit/services/test_goal_service.py

Day 1 creates a goal directly from a form. From Day 2 the chat flow creates goals too
(Router -> Clarifier -> Curriculum), but it still goes through create_goal() here, so the
rules (which space, priority score from the skill) live in exactly one place.
"""

from __future__ import annotations

import uuid

from app.core.errors import ForbiddenError, NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.models.goal import Goal, GoalStatus
from app.repositories import goal_repository, step_repository, user_repository, work_session_repository
from app.schemas.goal_schemas import GoalAreaIn, GoalCreate, GoalOut, GoalStepOut
from app.services.space_access import MANAGE_ROLES, resolve_writable_space, space_role
from app.skills import ics_export
from app.skills.priority_score import calculate_priority_score


def create_goal(ctx: UserContext, data: GoalCreate) -> GoalOut:
    space_id = resolve_writable_space(ctx, data.space_id)
    today = ctx.now().date()
    goal = Goal(
        space_id=space_id,
        created_by=ctx.user_id,
        goal_type=data.goal_type,
        title=data.title.strip(),
        deadline=data.deadline,
        priority=data.priority,
        importance=data.importance,
        priority_score=calculate_priority_score(data.deadline.date(), data.priority, data.importance, today),
        status=GoalStatus.DRAFT,
    )
    return GoalOut.model_validate(goal_repository.add_goal(ctx.db, goal))


def list_goals(ctx: UserContext) -> list[GoalOut]:
    return [GoalOut.model_validate(goal) for goal in goal_repository.list_goals(ctx.db)]


def get_goal(ctx: UserContext, goal_id: uuid.UUID) -> GoalOut:
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None:
        raise NotFoundError("Goal")
    return GoalOut.model_validate(goal)


def archive_goal(ctx: UserContext, goal_id: uuid.UUID) -> GoalOut:
    """Goals are archived, not deleted, so their history and charts survive."""
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None:
        raise NotFoundError("Goal")
    resolve_writable_space(ctx, goal.space_id)
    # A shared goal is the team's: a plain member can't archive a teammate's goal for everyone.
    if goal.created_by != ctx.user_id and space_role(ctx, goal.space_id) not in MANAGE_ROLES:
        raise ForbiddenError(
            "Only the person who made this goal, or the team's owner or a lead, can archive it."
        )
    goal.status = GoalStatus.ARCHIVED
    ctx.db.flush()
    return GoalOut.model_validate(goal)


def set_area(ctx: UserContext, goal_id: uuid.UUID, data: GoalAreaIn) -> GoalOut:
    """Move one of MY personal goals to another life area (team goals have no area)."""
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None or goal.created_by != ctx.user_id:
        raise NotFoundError("Goal")
    space = user_repository.get_personal_space(ctx.db, ctx.user_id)
    if space is None or goal.space_id != space.id:
        raise ForbiddenError("Life areas are for your personal plans.")
    goal.area = data.area
    ctx.db.flush()
    return GoalOut.model_validate(goal)


def list_steps(ctx: UserContext, goal_id: uuid.UUID) -> list[GoalStepOut]:
    """The goal's steps in order, each with its source (row-level security decides visibility)."""
    if goal_repository.get_goal(ctx.db, goal_id) is None:
        raise NotFoundError("Goal")
    return [GoalStepOut.model_validate(step) for step in step_repository.list_steps(ctx.db, goal_id)]


def export_ics(ctx: UserContext, goal_id: uuid.UUID, reminder_minutes: int) -> tuple[str, bytes]:
    """(file name, .ics bytes) of MY upcoming sessions of this goal, with an optional reminder each."""
    if not ics_export.valid_reminder(reminder_minutes):
        choices = ", ".join(map(str, ics_export.REMINDER_CHOICES))
        raise ValidationFailedError(f"Reminder must be one of {choices} minutes.")
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None:
        raise NotFoundError("Goal")
    now = ctx.now()
    rows = work_session_repository.list_goal_sessions(ctx.db, ctx.user_id, goal_id, now)
    sessions = [ics_export.IcsSession(s.id, title, s.starts_at, s.ends_at) for s, title in rows]
    body = ics_export.build_ics(goal.title, sessions, now, reminder_minutes)
    return ics_export.filename_for(goal.title), body
