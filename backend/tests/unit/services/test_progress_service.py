"""services/progress_service.py with stubbed repositories: which goals show and how the pieces fit."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.core.user_context import UserContext
from app.repositories.progress_repository import SessionRow, StepRow
from app.services import progress_service

GOAL = uuid.uuid4()


def test_progress_for_planned_goals_only(monkeypatch):
    now = datetime.now(UTC)
    goals = [
        SimpleNamespace(
            id=GOAL,
            title="GATE",
            domain="exam",
            plan_shape="effort",
            status="planned",
            deadline=now + timedelta(days=20),
            created_at=now - timedelta(days=10),
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            title="Draft",
            domain=None,
            plan_shape="effort",
            status="draft",
            deadline=now + timedelta(days=5),
            created_at=now,
        ),
    ]
    monkeypatch.setattr(progress_service.goal_repository, "list_goals", lambda db: goals)
    monkeypatch.setattr(
        progress_service.progress_repository,
        "list_steps",
        lambda db, ids: [StepRow(GOAL, 1, "Syllabus", 120), StepRow(GOAL, 2, "Papers", 180)],
    )
    done_at = now - timedelta(days=2)
    monkeypatch.setattr(
        progress_service.progress_repository,
        "list_sessions",
        lambda db, ids: [
            SessionRow(GOAL, 1, done_at, done_at + timedelta(minutes=90), "done", None),
            SessionRow(GOAL, 2, now + timedelta(days=1), now + timedelta(days=1, hours=1), "planned", None),
        ],
    )
    out = progress_service.get_progress(UserContext(db=None, user_id=uuid.uuid4()))  # type: ignore[arg-type]
    assert [g.title for g in out.goals] == ["GATE"]
    goal = out.goals[0]
    assert (goal.total_minutes, goal.done_minutes, goal.left_minutes, goal.percent) == (300, 90, 210, 30)
    assert goal.pace == "on_track" and goal.sessions_left == 1
    assert goal.burndown[0].actual == 300 and goal.burndown[-1].ideal == 0
    assert [(s.position, s.percent) for s in goal.steps] == [(1, 75), (2, 0)]
    assert sum(w.actual for w in out.weeks) == 90
