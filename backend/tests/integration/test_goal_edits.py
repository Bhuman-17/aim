"""
Changing a booked plan on a real database (migration 0017): preview -> approve -> undo.

Covers rename / reorder / add / delete of steps, a new deadline and budget, undo putting the plan back,
refusing to delete a step with done work, refusing a stale preview, the chat's updated plan for a booked
goal, and another user seeing nothing.

Runs as the `pilot_app` role with row-level security, inside ONE transaction that is rolled back at the
end, so nothing is left behind. Skipped when no database is configured.
"""

import uuid
from datetime import time, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.integrations.places import PlaceFinder
from app.models.work_session import WorkSessionStatus
from app.repositories import (
    goal_repository,
    goal_revision_repository,
    step_repository,
    user_repository,
    work_session_repository,
)
from app.schemas.goal_schemas import GoalEditIn, GoalStepEditIn
from app.services import goal_edit_service, plan_service, trip_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)

BUDGET = {
    "total_inr": 20000,
    "per_person": False,
    "lines": [
        {"label": "Travel", "percent": 60, "amount_inr": 12000},
        {"label": "Stay", "percent": 40, "amount_inr": 8000},
    ],
}


@pytest.fixture()
def db():
    url = (OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def _user(db: Session, name: str = "Edit") -> UserContext:
    user_id = get_or_create_user_id(db, f"test|edits-{uuid.uuid4().hex[:8]}", None, name)
    set_current_user(db, user_id)
    prefs = user_repository.get_preferences(db, user_id)
    if prefs is not None:
        prefs.day_start, prefs.day_end, prefs.work_weekdays = time(6, 30), time(23, 0), list(range(7))
    return UserContext(db=db, user_id=user_id)


def _step(position: int, title: str, minutes: int) -> dict:
    return {
        "position": position,
        "title": title,
        "description": f"{title}.",
        "size": "small",
        "est_minutes": minutes,
        "optional": False,
        "prereq_positions": [],
        "source_ref": {"url": "https://example.org/guide"},
    }


def _goal(ctx: UserContext) -> uuid.UUID:
    draft = {
        "title": "Trip test",
        "domain": "travel",
        "plan_shape": "effort",
        "summary": "s",
        "steps": [_step(1, "Pick dates", 60), _step(2, "Book hotel", 60), _step(3, "Pack bags", 60)],
        "budget": BUDGET,
    }
    answers = {"deadline": (ctx.now() + timedelta(days=14)).date().isoformat(), "level": "beginner"}
    return plan_service.approve_plan(ctx, draft, answers, [])


def _steps(ctx: UserContext, goal_id: uuid.UUID) -> list[tuple[str, int]]:
    return [(s.title, s.est_minutes) for s in step_repository.list_steps(ctx.db, goal_id)]


def _ids(ctx: UserContext, goal_id: uuid.UUID) -> list[uuid.UUID]:
    return [s.id for s in step_repository.list_steps(ctx.db, goal_id)]


def test_reorder_rename_add_delete_then_undo(db):
    ctx = _user(db)
    goal_id = _goal(ctx)
    before = _steps(ctx, goal_id)
    a, b, c = _ids(ctx, goal_id)
    edit = GoalEditIn(
        title="Goa trip",
        steps=[
            GoalStepEditIn(id=c, title="Pack light"),
            GoalStepEditIn(id=a, title="Pick dates"),
            GoalStepEditIn(title="Book a desert safari", est_minutes=90),
        ],
    )
    preview = goal_edit_service.propose(ctx, goal_id, edit)
    assert preview.status == "proposed"
    assert _steps(ctx, goal_id) == before  # nothing changes before approval
    assert any("Goa trip" in line for line in preview.summary)
    assert preview.sessions and preview.fits

    applied = goal_edit_service.approve(ctx, preview.id)
    assert applied.status == "applied" and applied.can_undo
    assert _steps(ctx, goal_id) == [("Pack light", 60), ("Pick dates", 60), ("Book a desert safari", 90)]
    goal = goal_repository.get_goal(ctx.db, goal_id)
    assert goal is not None and goal.title == "Goa trip"
    assert b not in _ids(ctx, goal_id)

    undone = goal_edit_service.undo(ctx, preview.id)
    assert undone.status == "undone"
    assert _steps(ctx, goal_id) == before
    assert _ids(ctx, goal_id) == [a, b, c]
    goal = goal_repository.get_goal(ctx.db, goal_id)
    assert goal is not None and goal.title == "Trip test"
    planned = goal_revision_repository.goal_sessions(ctx.db, goal_id, ctx.user_id)
    assert planned and {s.step_id for s in planned} <= {a, b, c}


def test_deadline_and_budget_change(db):
    ctx = _user(db)
    goal_id = _goal(ctx)
    new_day = (ctx.now() + timedelta(days=30)).date()
    preview = goal_edit_service.propose(ctx, goal_id, GoalEditIn(deadline=new_day, budget_total_inr=15000))
    goal_edit_service.approve(ctx, preview.id)
    goal = goal_repository.get_goal(ctx.db, goal_id)
    assert goal is not None
    assert goal.deadline.astimezone(ctx.tz).date() == new_day
    assert goal.budget["total_inr"] == 15000
    assert [line["amount_inr"] for line in goal.budget["lines"]] == [9000, 6000]


def test_a_past_deadline_is_refused(db):
    ctx = _user(db)
    goal_id = _goal(ctx)
    with pytest.raises(ValidationFailedError):
        goal_edit_service.propose(ctx, goal_id, GoalEditIn(deadline=ctx.now().date()))


def test_a_step_with_done_work_cannot_be_removed(db):
    ctx = _user(db)
    goal_id = _goal(ctx)
    a, b, c = _ids(ctx, goal_id)
    session = next(s for s in goal_revision_repository.goal_sessions(ctx.db, goal_id, ctx.user_id))
    session.status, session.actual_minutes = WorkSessionStatus.DONE, 30
    db.flush()
    done_step = session.step_id
    keep = [GoalStepEditIn(id=i, title="x") for i in (a, b, c) if i != done_step]
    with pytest.raises(ValidationFailedError, match="work done"):
        goal_edit_service.propose(ctx, goal_id, GoalEditIn(steps=keep))


def test_a_stale_preview_is_refused(db):
    ctx = _user(db)
    goal_id = _goal(ctx)
    first = goal_edit_service.propose(ctx, goal_id, GoalEditIn(title="First change"))
    second = goal_edit_service.propose(ctx, goal_id, GoalEditIn(hours_per_day=1))
    goal_edit_service.approve(ctx, second.id)  # sessions moved, so the first preview is out of date
    with pytest.raises(ValidationFailedError, match="changed since"):
        goal_edit_service.approve(ctx, first.id)
    goal_edit_service.reject(ctx, first.id)


def test_only_the_latest_change_can_be_undone(db):
    ctx = _user(db)
    goal_id = _goal(ctx)
    one = goal_edit_service.propose(ctx, goal_id, GoalEditIn(title="One"))
    goal_edit_service.approve(ctx, one.id)
    two = goal_edit_service.propose(ctx, goal_id, GoalEditIn(title="Two"))
    goal_edit_service.approve(ctx, two.id)
    with pytest.raises(ValidationFailedError, match="newer"):
        goal_edit_service.undo(ctx, one.id)
    goal_edit_service.undo(ctx, two.id)
    goal_edit_service.undo(ctx, one.id)
    goal = goal_repository.get_goal(ctx.db, goal_id)
    assert goal is not None and goal.title == "Trip test"
    assert [r.status for r in goal_edit_service.list_revisions(ctx, goal_id)].count("undone") == 2


def test_the_chats_updated_plan_replaces_steps_without_done_work(db):
    ctx = _user(db)
    goal_id = _goal(ctx)
    draft = {
        "title": "Trip test, cheaper",
        "steps": [_step(1, "Pick dates", 45), _step(2, "Book a hostel", 60)],
        "budget": {**BUDGET, "total_inr": 12000},
    }
    preview = goal_edit_service.propose_from_draft(ctx, goal_id, draft, None)
    assert preview.source == "chat"
    goal_edit_service.approve(ctx, preview.id)
    assert _steps(ctx, goal_id) == [("Pick dates", 45), ("Book a hostel", 60)]
    added = step_repository.list_steps(ctx.db, goal_id)
    assert all(s.source_ref == {"url": "https://example.org/guide"} for s in added)  # sources kept


def test_another_user_sees_nothing(db):
    owner = _user(db, "Owner")
    goal_id = _goal(owner)
    preview = goal_edit_service.propose(owner, goal_id, GoalEditIn(title="Mine"))
    other = _user(db, "Other")
    with pytest.raises(NotFoundError):
        goal_edit_service.list_revisions(other, goal_id)
    with pytest.raises(NotFoundError):
        goal_edit_service.approve(other, preview.id)


def test_an_approved_trip_is_due_on_its_last_day_and_an_edit_books_no_work_for_its_days(db):
    """Approve a 3-day trip: the day cards are three days in a row, the goal is due on the last one, and
    renaming the goal later keeps it so without turning "Day 2" into a work session."""
    ctx = _user(db, "Trip")
    first = (ctx.now() + timedelta(days=14)).date()
    titles = ["Book hotel", "Day 1: Fort walk", "Day 2: Lake", "Day 3: Museum"]
    draft = {
        "title": "Udaipur trip",
        "domain": "travel",
        "plan_shape": "itinerary",
        "summary": "s",
        "steps": [_step(n, title, 60) | {"lead_time": "early"} for n, title in enumerate(titles, 1)],
    }
    answers = {"fixed_date": first.isoformat(), "level": "beginner"}
    goal_id = plan_service.approve_plan(ctx, draft, answers, [])

    finder = PlaceFinder(enabled=False)
    expected = [first + timedelta(days=n) for n in range(3)]
    for _ in range(2):
        goal = goal_repository.get_goal(db, goal_id)
        assert goal is not None and goal.deadline.astimezone(ctx.tz).date() == expected[-1]
        trip = trip_service.trip_for(ctx, goal_id, finder)
        assert trip is not None and [d.date for d in trip.days] == expected
        booked = work_session_repository.first_starts_by_step(db, goal_id)
        by_id = {s.id: s.title for s in step_repository.list_steps(db, goal_id)}
        assert {by_id[i] for i in booked} == {"Book hotel"}
        revision = goal_edit_service.propose(ctx, goal_id, GoalEditIn(title="Udaipur with family"))
        goal_edit_service.approve(ctx, revision.id)
