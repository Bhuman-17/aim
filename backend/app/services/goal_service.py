"""
goal_service.py — Business logic for goals: create, list, read, archive.

Called by: api/routes/goal_routes.py (Day 1), agents/curriculum_agent.py (Day 2)
Calls:     repositories/goal_repository.py, services/space_access.py, skills/priority_score.py
Tested in: tests/unit/services/test_goal_service.py

Day 1 creates a goal directly from a form. From Day 2 the chat flow creates goals too
(Router -> Clarifier -> Curriculum), but it still goes through create_goal() here, so the
rules (which space, priority score from the skill) live in exactly one place.
"""

from __future__ import annotations

import uuid

from app.core.errors import ForbiddenError, NotFoundError
from app.core.user_context import UserContext
from app.models.goal import Goal, GoalStatus
from app.repositories import goal_repository
from app.schemas.goal_schemas import GoalCreate, GoalOut
from app.services.space_access import MANAGE_ROLES, resolve_writable_space, space_role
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
