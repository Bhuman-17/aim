"""
models — One file per database table (or a pair of closely related tables).

Importing this package registers every table with Base.metadata, which Alembic uses
to compare the models with the real database.
"""

from app.models.document import Chunk, Document
from app.models.event import Event
from app.models.goal import Goal, GoalAnswer
from app.models.invitation import Invitation
from app.models.plan_change import PlanChange
from app.models.preference import Preference
from app.models.space import Membership, Space
from app.models.step import Step
from app.models.user import User
from app.models.work_session import WorkSession

__all__ = [
    "Chunk",
    "Document",
    "Event",
    "Goal",
    "GoalAnswer",
    "Invitation",
    "Membership",
    "PlanChange",
    "Preference",
    "Space",
    "Step",
    "User",
    "WorkSession",
]
