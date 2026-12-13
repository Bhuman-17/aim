"""
progress_service.py — Builds the Progress screen: every planned goal's numbers, from SQL + skills.

Called by: api/routes/progress_routes.py (GET /api/v1/progress),
           services/insights_service.py (standings(): "Am I on track?"),
           services/reminder_service.py (goal_standings(): "goal at risk", the daily briefing)
Calls:     repositories/goal_repository.py, repositories/progress_repository.py, skills/progress.py,
           skills/standing.py, skills/life_areas.py (areas, balance, heatmap, streak, forecast),
           services/replan_service.py (fix_balance: the balance warning's preview)
Tested in: tests/unit/services/test_progress_service.py, tests/integration/test_progress.py

No model is involved: the numbers come from the database and skills/progress.py. A goal's plan
starts on the day it was created (or its first session, if earlier) and ends on its deadline.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from statistics import median

from app.core.errors import NotFoundError
from app.core.user_context import UserContext
from app.models.goal import Goal, GoalStatus
from app.repositories import goal_repository, progress_repository
from app.schemas.progress_schemas import (
    AreaWeekOut,
    BalanceOut,
    BurnPointOut,
    CheckinAreaOut,
    CheckinOut,
    DayOut,
    GoalProgressOut,
    ProgressOut,
    StepProgressOut,
    WeekOut,
)
from app.schemas.replan_schemas import PlanChangeOut
from app.services import replan_service
from app.skills import life_areas, progress, weekly_checkin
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
        goal_sessions = sessions[goal.id]
        is_trip = goal.area == "travel"
        goal_steps = progress.work_steps(steps[goal.id], goal_sessions, is_trip)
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
        forecast = life_areas.forecast_finish(summary.total_minutes, summary.done_minutes, start, today)
        at_risk = False
        if is_trip:
            last_day = goal.deadline.astimezone(ctx.tz).date()
            forecast, at_risk = progress.trip_forecast(
                summary.left_minutes, forecast, goal_sessions, last_day, now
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
                area=goal.area,
                start=start,
                forecast_finish=forecast,
                at_risk=at_risk,
                points_behind=life_areas.points_behind(
                    summary.total_minutes,
                    summary.done_minutes,
                    next((p.ideal for p in points if p.day == today), None),
                ),
                can_catch_up=any(s.status in ("missed", "partial") for s in goal_sessions),
            )
        )
    every_session = [s for goal_sessions in sessions.values() for s in goal_sessions]
    by_area = _area_sessions(goals, sessions)
    week = life_areas.area_week(by_area, now, ctx.tz)
    warning = life_areas.balance_warning(week)
    days = life_areas.daily_done(by_area, today, ctx.tz)
    week_done, week_due = life_areas.week_sessions(by_area, now, ctx.tz)
    checkin = weekly_checkin.summarise(by_area, today, ctx.tz) if weekly_checkin.show_checkin(today) else None
    return ProgressOut(
        goals=out,
        weeks=_weeks(progress.planned_vs_actual(every_session, today, ctx.tz)),
        areas=[AreaWeekOut(**w.__dict__) for w in week],
        balance=BalanceOut(**warning.__dict__, can_fix=_has_missed(goals, sessions, warning.slipping_area))
        if warning
        else None,
        days=[DayOut(day=d, minutes=m) for d, m in days],
        streak=life_areas.streak(days),
        best_streak=life_areas.best_streak(days),
        week_sessions_done=week_done,
        week_sessions_due=week_due,
        checkin=_checkin_out(checkin),
    )


def _checkin_out(week: weekly_checkin.WeeklyCheckin | None) -> CheckinOut | None:
    if week is None:
        return None
    values = dict(week.__dict__)
    values["areas"] = [CheckinAreaOut(**a.__dict__) for a in week.areas]
    return CheckinOut(**values)


def weekly_checkin_for(ctx: UserContext) -> weekly_checkin.WeeklyCheckin | None:
    """The week's check-in for the weekly email (any day: the check-in week of today)."""
    goals = [g for g in goal_repository.list_goals(ctx.db) if g.status in SHOWN]
    sessions = defaultdict(list)
    for s in progress_repository.list_sessions(ctx.db, [g.id for g in goals]):
        sessions[s.goal_id].append(
            progress.SessionFact(s.step_position, s.starts_at, s.ends_at, s.status, s.actual_minutes)
        )
    return weekly_checkin.summarise(_area_sessions(goals, sessions), ctx.now().date(), ctx.tz)


def _area_sessions(goals: list[Goal], sessions: dict) -> list[life_areas.AreaSession]:
    """Every session with its goal's life area (team goals, with no area, count as Personal)."""
    return [
        life_areas.AreaSession(
            goal.area or "personal", s.starts_at, s.booked_minutes, s.done_minutes, s.status
        )
        for goal in goals
        for s in sessions[goal.id]
    ]


def _has_missed(goals: list[Goal], sessions: dict, area: str) -> bool:
    return any(
        s.status in ("missed", "partial")
        for g in goals
        if (g.area or "personal") == area
        for s in sessions[g.id]
    )


def fix_balance(ctx: UserContext) -> PlanChangeOut | None:
    """ "Preview the move" under the balance warning: re-book the slipping area's missed work in free
    time (a proposed change, approved or undone like any other). None when nothing can move."""
    current = get_progress(ctx)
    if current.balance is None:
        return None
    area = current.balance.slipping_area
    ids = {g.goal_id for g in current.goals if (g.area or "personal") == area}
    name = life_areas.DEFAULT_NAMES.get(area, area.title())
    return replan_service.respread_missed(ctx, ids, f"Life balance: catch up on {name}")


def catch_up(ctx: UserContext, goal_id: uuid.UUID) -> PlanChangeOut | None:
    """Insights' fix button for one plan: re-book its missed work in free time (a proposed change)."""
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None:
        raise NotFoundError("Goal")
    return replan_service.respread_missed(ctx, {goal.id}, f"Catch up on {goal.title}")


def standings(ctx: UserContext) -> list[str]:
    """ "Am I on track?": one plain sentence per planned goal (skills/standing.py), deadline first."""
    return [result.sentence(goal.title) for goal, result in goal_standings(ctx)]


def goal_standings(ctx: UserContext) -> list[tuple[Goal, Standing]]:
    """Each planned goal with its standing (done | on track | ahead | slightly behind | at risk)."""
    goals = [g for g in goal_repository.list_goals(ctx.db) if g.status == GoalStatus.PLANNED]
    ids = [g.id for g in goals]
    steps = defaultdict(list)
    for row in progress_repository.list_steps(ctx.db, ids):
        steps[row.goal_id].append(progress.StepFact(row.position, row.title, row.est_minutes))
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
            sum(
                s.est_minutes
                for s in progress.work_steps(steps[goal.id], goal_sessions, goal.area == "travel")
            ),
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
