"""
progress_service.py — Builds the Progress screen: every planned goal's numbers, from SQL + skills.

Called by: api/routes/progress_routes.py (GET /api/v1/progress),
           services/insights_service.py (standings(): "Am I on track?"),
           services/reminder_service.py (goal_standings(): "goal at risk", the daily briefing)
Calls:     repositories/goal_repository.py, repositories/progress_repository.py, skills/progress.py,
           skills/standing.py
Tested in: tests/unit/services/test_progress_service.py, tests/integration/test_progress.py

No model is involved: the numbers come from the database and skills/progress.py. A goal's plan
starts on the day it was created (or its first session, if earlier) and ends on its deadline.
"""

from __future__ import annotations

from collections import defaultdict
from statistics import median

from app.core.user_context import UserContext
from app.models.goal import Goal, GoalStatus
from app.repositories import goal_repository, progress_repository
from app.schemas.progress_schemas import (
    BurnPointOut,
    GoalProgressOut,
    ProgressOut,
    StepProgressOut,
    WeekOut,
)
from app.skills import progress
from app.skills.standing import Standing, standing

SHOWN = {GoalStatus.PLANNED, GoalStatus.DONE}


def get_progress(ctx: UserContext) -> ProgressOut:
    goals = [g for g in goal_repository.list_goals(ctx.db) if g.status in SHOWN]
    ids = [g.id for g in goals]
    steps = defaultdict(list)
    for row in progress_repository.list_steps(ctx.db, ids):
        steps[row.goal_id].append(progress.StepFact(row.position, row.title, row.est_minutes))
    sessions = defaultdict(list)
    for s in progress_repository.list_sessions(ctx.db, ids):
        sessions[s.goal_id].append(
            progress.SessionFact(s.step_position, s.starts_at, s.ends_at, s.status, s.actual_minutes)
        )

    now = ctx.now()
    today = now.date()
    out = []
    for goal in sorted(goals, key=lambda g: g.deadline):
        goal_steps, goal_sessions = steps[goal.id], sessions[goal.id]
        summary = progress.summarise(goal_steps, goal_sessions, now)
        start = goal.created_at.astimezone(ctx.tz).date()
        if goal_sessions:
            start = min(start, min(s.starts_at for s in goal_sessions).astimezone(ctx.tz).date())
        points = progress.burndown(
            summary.total_minutes,
            start,
            goal.deadline.astimezone(ctx.tz).date(),
            goal_sessions,
            today,
            ctx.tz,
        )
        out.append(
            GoalProgressOut(
                goal_id=goal.id,
                title=goal.title,
                domain=goal.domain,
                plan_shape=goal.plan_shape,
                deadline=goal.deadline,
                total_minutes=summary.total_minutes,
                done_minutes=summary.done_minutes,
                left_minutes=summary.left_minutes,
                percent=summary.percent,
                due_minutes=summary.due_minutes,
                pace=summary.pace.value,
                sessions_done=summary.sessions_done,
                sessions_missed=summary.sessions_missed,
                sessions_left=summary.sessions_left,
                next_session=summary.next_session,
                burndown=[BurnPointOut(day=p.day, ideal=p.ideal, actual=p.actual) for p in points],
                weeks=_weeks(progress.planned_vs_actual(goal_sessions, today, ctx.tz)),
                steps=[
                    StepProgressOut(
                        position=b.position,
                        title=b.title,
                        est_minutes=b.est_minutes,
                        done_minutes=b.done_minutes,
                        percent=b.percent,
                    )
                    for b in progress.step_progress(goal_steps, goal_sessions)
                ],
            )
        )
    every_session = [s for goal_sessions in sessions.values() for s in goal_sessions]
    return ProgressOut(goals=out, weeks=_weeks(progress.planned_vs_actual(every_session, today, ctx.tz)))


def standings(ctx: UserContext) -> list[str]:
    """ "Am I on track?": one plain sentence per planned goal (skills/standing.py), deadline first."""
    return [result.sentence(goal.title) for goal, result in goal_standings(ctx)]


def goal_standings(ctx: UserContext) -> list[tuple[Goal, Standing]]:
    """Each planned goal with its standing (done | on track | ahead | slightly behind | at risk)."""
    goals = [g for g in goal_repository.list_goals(ctx.db) if g.status == GoalStatus.PLANNED]
    ids = [g.id for g in goals]
    totals: dict = defaultdict(int)
    for row in progress_repository.list_steps(ctx.db, ids):
        totals[row.goal_id] += row.est_minutes
    sessions = defaultdict(list)
    for s in progress_repository.list_sessions(ctx.db, ids):
        sessions[s.goal_id].append(
            progress.SessionFact(s.step_position, s.starts_at, s.ends_at, s.status, s.actual_minutes)
        )
    today = ctx.now().date()
    out: list[tuple[Goal, Standing]] = []
    for goal in sorted(goals, key=lambda g: g.deadline):
        goal_sessions = sessions[goal.id]
        start = goal.created_at.astimezone(ctx.tz).date()
        if goal_sessions:
            start = min(start, min(s.starts_at for s in goal_sessions).astimezone(ctx.tz).date())
        length = round(median(s.booked_minutes for s in goal_sessions)) if goal_sessions else 60
        result = standing(
            totals[goal.id],
            sum(s.done_minutes for s in goal_sessions),
            start,
            goal.deadline.astimezone(ctx.tz).date(),
            today,
            length,
        )
        out.append((goal, result))
    return out


def _weeks(bars: list[progress.WeekBar]) -> list[WeekOut]:
    return [WeekOut(week_start=w.week_start, planned=w.planned, actual=w.actual) for w in bars]
