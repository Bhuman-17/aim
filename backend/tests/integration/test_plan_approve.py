"""
Approving a plan on a real database: the goal keeps its "Book and do" links and budget (migration 0013).

Runs plan_service.approve_plan as the `pilot_app` role with row-level security, inside ONE transaction
that is rolled back at the end, so nothing is left behind. Skipped when no database is configured
(tests/integration/db_target.py).
"""

import uuid
from datetime import time, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_user
from app.repositories import goal_repository, user_repository
from app.schemas.goal_schemas import GoalOut
from app.services import plan_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)

LINKS = [
    {
        "kind": "train",
        "label": "Official: IRCTC trains",
        "url": "https://www.irctc.co.in/",
        "source": "template",
    },
]
BUDGET = {
    "total_inr": 20000,
    "per_person": False,
    "lines": [
        {"label": "Travel", "percent": 60, "amount_inr": 12000},
        {"label": "Stay", "percent": 40, "amount_inr": 8000},
    ],
}


@pytest.fixture()
def ctx():
    url = (OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as db:
        db.execute(text("SET LOCAL ROLE pilot_app"))
        user_id = get_or_create_user_id(db, f"test|approve-{uuid.uuid4().hex[:8]}", None, "Approve")
        set_current_user(db, user_id)
        prefs = user_repository.get_preferences(db, user_id)
        if prefs is not None:
            prefs.day_start, prefs.day_end, prefs.work_weekdays = time(6, 30), time(23, 0), list(range(7))
        yield UserContext(db=db, user_id=user_id)
        db.rollback()
    engine.dispose()


def _draft(links=None, budget=None):
    step = {
        "position": 1,
        "title": "Pick dates and book",
        "description": "Compare trains and book.",
        "size": "small",
        "est_minutes": 60,
        "optional": False,
        "prereq_positions": [],
        "source_ref": {"url": "https://www.irctc.co.in/"},
    }
    draft = {
        "title": "Trip test",
        "domain": "travel",
        "plan_shape": "effort",
        "summary": "s",
        "steps": [step],
    }
    if links is not None:
        draft["links"] = links
    if budget is not None:
        draft["budget"] = budget
    return draft


def _answers(ctx):
    return {"deadline": (ctx.now() + timedelta(days=10)).date().isoformat(), "level": "beginner"}


def test_approve_saves_links_and_budget_with_the_goal(ctx):
    goal_id = plan_service.approve_plan(ctx, _draft(LINKS, BUDGET), _answers(ctx), [])
    goal = goal_repository.get_goal(ctx.db, goal_id)
    assert goal is not None
    out = GoalOut.model_validate(goal)
    assert [link.url for link in out.links] == ["https://www.irctc.co.in/"]
    assert out.budget is not None and out.budget.total_inr == 20000
    assert [line.amount_inr for line in out.budget.lines] == [12000, 8000]


def test_a_plan_without_links_or_budget_saves_empty_values(ctx):
    goal = goal_repository.get_goal(ctx.db, plan_service.approve_plan(ctx, _draft(), _answers(ctx), []))
    assert goal is not None
    out = GoalOut.model_validate(goal)
    assert out.links == [] and out.budget is None


def test_an_approved_trip_puts_each_day_on_its_real_date(ctx):
    """Day run 12 Dec item 6: "Day 1: ..." is an all-day entry on the trip's first day, not a session."""
    from app.repositories import event_repository, work_session_repository

    start = (ctx.now() + timedelta(days=20)).date()
    draft = _draft()
    draft["plan_shape"] = "itinerary"
    draft["steps"][0]["lead_time"] = "early"
    day1 = {**draft["steps"][0], "position": 2, "title": "Day 1: arrive and rest", "lead_time": "late"}
    day2 = {**draft["steps"][0], "position": 3, "title": "Day 2: old town", "lead_time": "late"}
    draft["steps"] += [day1, day2]
    answers = {"fixed_date": start.isoformat(), "end_date": (start + timedelta(days=1)).isoformat()}
    goal_id = plan_service.approve_plan(ctx, draft, answers, [])
    window = (ctx.now(), ctx.now() + timedelta(days=40))
    days = [e for e in event_repository.list_events_touching(ctx.db, *window) if e.title.startswith("Day ")]
    assert [
        (e.title, e.starts_at.astimezone(ctx.tz).date()) for e in sorted(days, key=lambda e: e.starts_at)
    ] == [
        ("Day 1: arrive and rest", start),
        ("Day 2: old town", start + timedelta(days=1)),
    ]
    sessions = work_session_repository.list_goal_sessions(ctx.db, ctx.user_id, goal_id, ctx.now())
    assert sessions and all(s.starts_at.astimezone(ctx.tz).date() < start for s, _ in sessions)  # prep only


def test_the_booked_summary_counts_the_sessions_the_approval_wrote(ctx):
    """The chat's "Done!" reply quotes these numbers (critic_agent.done_message)."""
    from app.repositories import work_session_repository

    goal_id = plan_service.approve_plan(ctx, _draft(), _answers(ctx), [])
    rows = work_session_repository.list_goal_sessions(ctx.db, ctx.user_id, goal_id, ctx.now())
    out = plan_service.booked_summary(ctx, goal_id)
    assert out["sessions"] == len(rows) > 0
    assert out["minutes"] == sum(int((s.ends_at - s.starts_at).total_seconds() // 60) for s, _ in rows)
    assert out["first_title"] == rows[0][1] and out["first_at"].endswith("+05:30")
    assert out["unplaced_minutes"] == 0


def test_the_booked_summary_counts_the_work_that_did_not_fit(ctx):
    """Reviewer round 2: "Done!" was silent about work left out of the calendar."""
    draft = _draft()
    draft["steps"][0]["est_minutes"] = 60_000  # far more than ten days can hold
    out = plan_service.booked_summary(ctx, plan_service.approve_plan(ctx, draft, _answers(ctx), []))
    assert out["unplaced_minutes"] == 60_000 - out["minutes"] > 0
