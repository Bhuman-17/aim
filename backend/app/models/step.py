"""
step.py — The `steps` table: the ordered parts of a goal (concepts, tasks or trip stops).

Called by: repositories/step_repository.py
Calls:     db/base.py
Tested in: tests/integration/test_plan_flow.py (Day 2)

`size` is chosen by the model; `est_minutes` is ALWAYS computed by skills/effort_estimator.py.
`source_ref` holds where the step came from, e.g. {"kind": "document", "document_id": "...", "page": 4}
or {"kind": "web", "url": "..."}. A step without a source is flagged by the Critic.
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import ARRAY, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, IdMixin


class StepStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class Step(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "steps"

    goal_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("goals.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    size: Mapped[str] = mapped_column(String(16))
    est_minutes: Mapped[int] = mapped_column(Integer)
    prereq_step_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    source_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(16), default=StepStatus.TODO)
