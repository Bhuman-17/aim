"""
demo_service.py — Writes (or resets) the shared read-only demo account: three sample goals with plans,
a few calendar events and memory facts, laid out around today.

Called by: scripts/seed_demo.py (by hand), jobs/demo_reset.py (nightly, only when DEMO_ENABLED and
           the demo account already exists)
Calls:     repositories/demo_repository.py, goal / step / event / fact / user repositories,
           skills/demo_data.py (all the content and every number)
Tested in: tests/integration/test_demo_seed.py

The caller opens the transaction as the demo user (row-level security on). Resetting is "clear my own
rows, then write the demo again", so running it twice gives the same demo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.user_context import UserContext
from app.models.event import Event, EventKind
from app.models.goal import Goal, GoalStatus
from app.models.step import Step, StepStatus
from app.models.work_session import WorkSession
from app.repositories import (
    demo_repository,
    event_repository,
    fact_repository,
    goal_repository,
    step_repository,
    user_repository,
)
from app.services.plan_service import TRIP_DAY
from app.skills import demo_data


@dataclass(frozen=True)
class DemoSeeded:
    goals: int
    steps: int
    sessions: int
    events: int
    facts: int


def reset(ctx: UserContext) -> DemoSeeded:
    db, me = ctx.db, ctx.user_id
    user = user_repository.get_user(db, me)
    space = user_repository.get_personal_space(db, me)
    if user is None or space is None:
        raise RuntimeError("The demo user has no personal space yet.")
    now = ctx.now()
    today = now.date()
    if user.terms_accepted_at is None:
        user_repository.set_terms_accepted(db, user, now)
    demo_repository.clear_own_rows(db, me)

    plan = demo_data.sessions(today, ctx.tz)
    steps_written = 0
    for g, item in enumerate(demo_data.GOALS):
        goal = goal_repository.add_goal(
            db,
            Goal(
                space_id=space.id,
                created_by=me,
                goal_type=item.goal_type,
                domain=item.domain,
                plan_shape=item.plan_shape,
                title=item.title,
                deadline=demo_data.deadline(item, today, ctx.tz),
                priority=item.priority,
                importance="normal",
                status=GoalStatus.PLANNED,
                area=item.area,
            ),
        )
        steps = step_repository.add_steps(
            db,
            [
                Step(
                    goal_id=goal.id,
                    position=s + 1,
                    title=step.title,
                    description=step.description,
                    size=step.size.value,
                    est_minutes=demo_data.step_minutes(step),
                    source_ref={"kind": "url", "url": step.source_url, "title": step.source_title},
                    status=StepStatus.DONE if _all_done(plan, g, s) else StepStatus.TODO,
                )
                for s, step in enumerate(item.steps)
            ],
        )
        steps_written += len(steps)
        step_repository.add_sessions(
            db,
            [
                WorkSession(
                    step_id=steps[p.step_index].id,
                    user_id=me,
                    starts_at=p.starts_at,
                    ends_at=p.ends_at,
                    status=p.status,
                    actual_minutes=p.actual_minutes,
                )
                for p in plan
                if p.goal_index == g
            ],
        )

    trip = demo_data.trip_days(today)
    for g, s, day in trip:  # whole days, like an approved trip (plan_service)
        event_repository.add_event(
            db,
            Event(
                space_id=space.id,
                owner_id=me,
                title=demo_data.GOALS[g].steps[s].title,
                starts_at=datetime.combine(day, TRIP_DAY[0], ctx.tz),
                ends_at=datetime.combine(day, TRIP_DAY[1], ctx.tz),
                kind=EventKind.FIXED,
            ),
        )
    for title, offset, hour, hours in demo_data.EVENTS:
        start = now.replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=offset)
        event_repository.add_event(
            db,
            Event(
                space_id=space.id,
                owner_id=me,
                title=title,
                starts_at=start,
                ends_at=start + timedelta(hours=hours),
            ),
        )
    for key, value, category in demo_data.FACTS:
        fact_repository.upsert_fact(db, me, key, value, category, "user")
    db.flush()
    return DemoSeeded(
        len(demo_data.GOALS),
        steps_written,
        len(plan),
        len(demo_data.EVENTS) + len(trip),
        len(demo_data.FACTS),
    )


def _all_done(plan: list[demo_data.DemoSession], goal_index: int, step_index: int) -> bool:
    mine = [p for p in plan if (p.goal_index, p.step_index) == (goal_index, step_index)]
    return bool(mine) and all(p.status == "done" for p in mine)
