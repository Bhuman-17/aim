"""
goal_edit_service.py — Change a booked plan later: preview → approve → undo (migration 0017).

  propose(ctx, goal_id, edit, source)   rename / move / delete / add steps, deadline, hours per day,
                                        budget -> a preview (what changes, does it fit, the new sessions),
                                        saved as a *proposed* revision. Nothing changes yet.
  approve(ctx, revision_id)             apply it (refused if the plan changed since the preview)
  reject(ctx, revision_id)              drop it
  undo(ctx, revision_id)                put the plan back as it was (only the latest applied revision,
                                        and only while no work was recorded on the new sessions)
  propose_from_draft(ctx, goal_id, draft)  the chat's updated plan for an already booked goal
                                        ("make it cheaper", "Change my answers" after booking)

Done work is never touched: done / partial / missed and pinned sessions stay; only future planned
sessions are re-planned, with the scheduler (skills/scheduler.py) over the work still to do. Every
number comes from the user's input or the skills (CLAUDE.md rule 1).

Called by: api/routes/goal_routes.py, services/chat_service.py
Calls:     repositories/goal_revision_repository.py, goal_repository, step_repository,
           services/calendar_service.py, skills/goal_edit.py, skills/scheduler.py
Tested in: tests/integration/test_goal_edits.py
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Any

from app.core.errors import ForbiddenError, NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.models.goal import Goal
from app.models.goal_revision import GoalRevision
from app.models.step import Step
from app.models.work_session import WorkSession, WorkSessionStatus
from app.repositories import goal_repository, goal_revision_repository, step_repository, user_repository
from app.schemas.goal_schemas import GoalEditIn, GoalRevisionOut, GoalStepEditIn, RevisionSessionOut
from app.services import calendar_service
from app.skills import goal_edit
from app.skills.goal_edit import EditError, StepState, StepWanted
from app.skills.priority_score import Importance, Priority, calculate_priority_score
from app.skills.scheduler import FocusLevel, StepToSchedule, rules_for_focus, schedule_steps
from app.skills.trip_extras import day_number

MIN_SLOT_MINUTES = 15


def _minutes(s: WorkSession) -> int:
    return int((s.ends_at - s.starts_at).total_seconds() // 60)


def _done(s: WorkSession) -> int:
    if s.status == WorkSessionStatus.DONE:
        return max(0, s.actual_minutes if s.actual_minutes is not None else _minutes(s))
    if s.status == WorkSessionStatus.PARTIAL:
        return max(0, s.actual_minutes or 0)
    return 0


def _own_goal(ctx: UserContext, goal_id: uuid.UUID) -> Goal:
    goal = goal_repository.get_goal(ctx.db, goal_id)
    if goal is None:
        raise NotFoundError("Goal")
    if goal.created_by != ctx.user_id:
        raise ForbiddenError("Only the person who made this plan can change it.")
    return goal


class _State:
    """The goal as it is now: steps with done work, and the future planned sessions an edit may move."""

    def __init__(self, ctx: UserContext, goal: Goal) -> None:
        now = ctx.now()
        self.goal = goal
        self.steps = step_repository.list_steps(ctx.db, goal.id)
        sessions = goal_revision_repository.goal_sessions(ctx.db, goal.id, ctx.user_id)
        self.movable = [
            s
            for s in sessions
            if s.status == WorkSessionStatus.PLANNED and s.starts_at >= now and not s.is_pinned
        ]
        movable_ids = {s.id for s in self.movable}
        self.done: dict[uuid.UUID, int] = {}
        self.held: dict[uuid.UUID, int] = {}  # pinned or past-but-unmarked planned time: not re-planned
        for s in sessions:
            self.done[s.step_id] = self.done.get(s.step_id, 0) + _done(s)
            if s.status == WorkSessionStatus.PLANNED and s.id not in movable_ids:
                self.held[s.step_id] = self.held.get(s.step_id, 0) + _minutes(s)

    def step_states(self) -> list[StepState]:
        return [
            StepState(
                id=str(s.id),
                title=s.title,
                position=s.position,
                est_minutes=s.est_minutes,
                done_minutes=self.done.get(s.id, 0),
                description=s.description,
                size=s.size,
                source_ref=s.source_ref,
            )
            for s in self.steps
        ]

    def snapshot(self) -> dict[str, Any]:
        g = self.goal
        return {
            "goal": {"title": g.title, "deadline": g.deadline.isoformat(), "budget": g.budget},
            "steps": [_step_json(s) for s in self.step_states()],
            "sessions": [_session_json(s) for s in self.movable],
        }


def _step_json(s: StepState) -> dict[str, Any]:
    return {
        "id": s.id,
        "title": s.title,
        "position": s.position,
        "est_minutes": s.est_minutes,
        "description": s.description,
        "size": s.size,
        "source_ref": s.source_ref,
    }


def _session_json(s: WorkSession) -> dict[str, Any]:
    return {
        "id": str(s.id),
        "step_id": str(s.step_id),
        "starts_at": s.starts_at.isoformat(),
        "ends_at": s.ends_at.isoformat(),
    }


def _wanted(steps: list[GoalStepEditIn]) -> list[StepWanted]:
    return [StepWanted(s.title, str(s.id) if s.id else None, s.est_minutes) for s in steps]


def propose(ctx: UserContext, goal_id: uuid.UUID, edit: GoalEditIn, source: str = "page") -> GoalRevisionOut:
    goal = _own_goal(ctx, goal_id)
    state = _State(ctx, goal)
    current = state.step_states()
    try:
        plan = (
            goal_edit.apply_step_edits(current, _wanted(edit.steps), uuid.uuid4)
            if edit.steps is not None
            else goal_edit.StepPlan(current)
        )
        deadline_day = edit.deadline or goal.deadline.astimezone(ctx.tz).date()
        if edit.deadline is not None:
            goal_edit.check_deadline(edit.deadline, ctx.now().date())
        budget = (
            goal_edit.rescale_budget(goal.budget, edit.budget_total_inr)
            if edit.budget_total_inr is not None
            else goal.budget
        )
    except EditError as error:
        raise ValidationFailedError(str(error)) from error
    title = " ".join((edit.title or goal.title).split())[:300]
    return _save_proposal(ctx, state, plan, title, deadline_day, budget, edit.hours_per_day, source)


def _save_proposal(
    ctx: UserContext,
    state: _State,
    plan: goal_edit.StepPlan,
    title: str,
    deadline_day: date,
    budget: dict[str, Any] | None,
    hours_per_day: float | None,
    source: str,
) -> GoalRevisionOut:
    goal = state.goal
    now = ctx.now()
    deadline = (
        goal.deadline
        if deadline_day == goal.deadline.astimezone(ctx.tz).date()
        else datetime.combine(deadline_day, time(0, 0), ctx.tz)
    )
    prefs = user_repository.get_preferences(ctx.db, ctx.user_id)
    focus = FocusLevel(prefs.focus_level) if prefs else FocusLevel.MEDIUM
    rules = (
        goal_edit.rules_for_hours(focus, hours_per_day)
        if hours_per_day
        else rules_for_focus(focus, prefs.max_sessions_per_day if prefs else 2)
    )
    free = calendar_service.free_blocks(
        ctx, now, max(deadline, now), MIN_SLOT_MINUTES, exclude_session_ids={s.id for s in state.movable}
    )
    to_do = []
    for s in plan.steps:
        if goal.area == "travel" and day_number(s.title) is not None:
            continue  # a day of the trip is on the calendar as that day, never a work session before it
        held = state.held.get(uuid.UUID(s.id), 0) if s.id not in plan.added_ids else 0
        left = max(0, goal_edit.remaining_minutes(s) - held)
        if left:
            to_do.append(StepToSchedule(s.id, s.title, left))
    result = schedule_steps(to_do, free, rules, deadline)
    titles = {s.id: s.title for s in plan.steps}
    sessions = [
        {
            "id": str(uuid.uuid4()),
            "step_id": sess.step_id,
            "starts_at": sess.block.start.isoformat(),
            "ends_at": sess.block.end.isoformat(),
        }
        for sess in result.sessions
    ]
    before = state.snapshot()
    after = {
        "goal": {"title": title, "deadline": deadline.isoformat(), "budget": budget},
        "steps": [_step_json(s) for s in plan.steps],
        "removed_step_ids": [s.id for s in plan.removed],
        "added_step_ids": plan.added_ids,
        "sessions": sessions,
        "fits": result.leftover_minutes == 0,
        "needed_minutes": result.needed_minutes,
        "available_minutes": result.available_minutes,
        "leftover_minutes": result.leftover_minutes,
        "titles": titles,
    }
    summary = goal_edit.change_lines(
        {
            "title": goal.title,
            "deadline": goal.deadline.astimezone(ctx.tz).date(),
            "budget": goal.budget,
            "steps": state.step_states(),
        },
        {"title": title, "deadline": deadline_day, "budget": budget},
        plan,
        hours_per_day,
    )
    summary.append(f"{len(sessions)} upcoming sessions planned (was {len(state.movable)}).")
    if result.leftover_minutes:
        hours = round(result.leftover_minutes / 60, 1)
        summary.append(f"It doesn't all fit: {hours:g} h of work has no free slot before the deadline.")
    revision = goal_revision_repository.add(
        ctx.db,
        GoalRevision(
            goal_id=goal.id, user_id=ctx.user_id, source=source, summary=summary, before=before, after=after
        ),
    )
    return _out(ctx, revision)


def _out(ctx: UserContext, r: GoalRevision) -> GoalRevisionOut:
    a = r.after
    titles = a.get("titles", {})
    latest = goal_revision_repository.latest_applied(ctx.db, r.goal_id) if r.status == "applied" else None
    return GoalRevisionOut(
        id=r.id,
        goal_id=r.goal_id,
        source=r.source,
        status=r.status,
        summary=list(r.summary),
        fits=bool(a.get("fits", True)),
        needed_minutes=int(a.get("needed_minutes", 0)),
        available_minutes=int(a.get("available_minutes", 0)),
        leftover_minutes=int(a.get("leftover_minutes", 0)),
        sessions=[
            RevisionSessionOut(
                step_title=titles.get(s["step_id"], "Step"),
                starts_at=datetime.fromisoformat(s["starts_at"]),
                ends_at=datetime.fromisoformat(s["ends_at"]),
            )
            for s in a.get("sessions", [])
        ],
        created_at=r.created_at,
        can_undo=latest is not None and latest.id == r.id,
    )


def list_revisions(ctx: UserContext, goal_id: uuid.UUID) -> list[GoalRevisionOut]:
    _own_goal(ctx, goal_id)
    return [_out(ctx, r) for r in goal_revision_repository.list_for_goal(ctx.db, goal_id)]


def _load(ctx: UserContext, revision_id: uuid.UUID) -> GoalRevision:
    revision = goal_revision_repository.get(ctx.db, revision_id)
    if revision is None:
        raise NotFoundError("Change")
    return revision


def _ids(sessions: list[dict[str, Any]]) -> set[str]:
    return {s["id"] for s in sessions}


def approve(ctx: UserContext, revision_id: uuid.UUID) -> GoalRevisionOut:
    revision = _load(ctx, revision_id)
    if revision.status != "proposed":
        raise ValidationFailedError("This change was already decided.")
    goal = _own_goal(ctx, revision.goal_id)
    state = _State(ctx, goal)
    now_steps = {(s["id"], s["title"], s["est_minutes"]) for s in state.snapshot()["steps"]}
    was_steps = {(s["id"], s["title"], s["est_minutes"]) for s in revision.before["steps"]}
    if _ids(state.snapshot()["sessions"]) != _ids(revision.before["sessions"]) or now_steps != was_steps:
        raise ValidationFailedError("The plan changed since this preview. Please preview the change again.")
    _apply(ctx, state, revision.after)
    revision.status, revision.decided_at = "applied", ctx.now()
    ctx.db.flush()
    return _out(ctx, revision)


def reject(ctx: UserContext, revision_id: uuid.UUID) -> GoalRevisionOut:
    revision = _load(ctx, revision_id)
    if revision.status != "proposed":
        raise ValidationFailedError("This change was already decided.")
    revision.status, revision.decided_at = "rejected", ctx.now()
    ctx.db.flush()
    return _out(ctx, revision)


def undo(ctx: UserContext, revision_id: uuid.UUID) -> GoalRevisionOut:
    revision = _load(ctx, revision_id)
    if revision.status != "applied":
        raise ValidationFailedError("Only an applied change can be undone.")
    latest = goal_revision_repository.latest_applied(ctx.db, revision.goal_id)
    if latest is None or latest.id != revision.id:
        raise ValidationFailedError("Undo the newer change first.")
    goal = _own_goal(ctx, revision.goal_id)
    state = _State(ctx, goal)
    still = _ids(state.snapshot()["sessions"])
    if not _ids(revision.after["sessions"]) <= still | _past(ctx, revision.after["sessions"]):
        raise ValidationFailedError("Work was recorded on the new plan, so this change can't be undone.")
    created = revision.after.get("added_step_ids", [])
    if any(state.done.get(uuid.UUID(sid), 0) for sid in created):
        raise ValidationFailedError("Work was recorded on an added step, so this change can't be undone.")
    _apply(ctx, state, revision.before, remove=created)
    revision.status, revision.decided_at = "undone", ctx.now()
    ctx.db.flush()
    return _out(ctx, revision)


def _past(ctx: UserContext, sessions: list[dict[str, Any]]) -> set[str]:
    """Sessions of the new plan whose start has passed (no longer 'future'), still fine to undo."""
    now = ctx.now()
    return {s["id"] for s in sessions if datetime.fromisoformat(s["starts_at"]) < now}


def _apply(
    ctx: UserContext,
    state: _State,
    target: dict[str, Any],
    remove: list[str] | None = None,
) -> None:
    """Make the goal, its steps and its future planned sessions look like `target`."""
    goal = state.goal
    db = ctx.db
    now = ctx.now()
    g = target["goal"]
    goal.title = g["title"]
    goal.deadline = datetime.fromisoformat(g["deadline"])
    goal.budget = g["budget"]
    goal.priority_score = calculate_priority_score(
        goal.deadline.astimezone(ctx.tz).date(),
        Priority(goal.priority),
        Importance(goal.importance),
        ctx.now().date(),
    )
    # 1. future planned sessions go; the target's come back with their own ids
    goal_revision_repository.delete_sessions(db, [s.id for s in state.movable])
    # 2. steps: remove, then park positions out of the way (UNIQUE (goal_id, position)), then set them
    target_ids = {s["id"] for s in target["steps"]}
    gone = [s.id for s in state.steps if str(s.id) not in target_ids] + [uuid.UUID(x) for x in remove or []]
    goal_revision_repository.delete_steps(db, list(dict.fromkeys(gone)))
    existing = {str(s.id): s for s in state.steps if s.id not in gone}
    for step in existing.values():
        step.position += 10_000
    db.flush()
    new_steps = []
    for s in target["steps"]:
        if s["id"] in existing:
            step = existing[s["id"]]
            step.title, step.position, step.est_minutes, step.size = (
                s["title"],
                s["position"],
                s["est_minutes"],
                s["size"],
            )
        else:  # added by this change, or put back by an undo
            new_steps.append(
                Step(
                    id=uuid.UUID(s["id"]),
                    goal_id=goal.id,
                    position=s["position"],
                    title=s["title"],
                    description=s.get("description"),
                    size=s["size"],
                    est_minutes=s["est_minutes"],
                    prereq_step_ids=[],
                    source_ref=s.get("source_ref"),
                )
            )
    if new_steps:
        step_repository.add_steps(db, new_steps)
    live = {s["id"] for s in target["steps"]}
    for step in existing.values():
        step.prereq_step_ids = [p for p in step.prereq_step_ids or [] if str(p) in live]
    db.flush()
    step_repository.add_sessions(
        db,
        [
            WorkSession(
                id=uuid.UUID(s["id"]),
                step_id=uuid.UUID(s["step_id"]),
                user_id=ctx.user_id,
                starts_at=datetime.fromisoformat(s["starts_at"]),
                ends_at=datetime.fromisoformat(s["ends_at"]),
            )
            for s in target["sessions"]
            if s["step_id"] in live and datetime.fromisoformat(s["starts_at"]) >= now  # no past sessions back
        ],
    )


def propose_from_draft(
    ctx: UserContext, goal_id: uuid.UUID, draft: dict[str, Any], deadline_day: date | None
) -> GoalRevisionOut:
    """The chat's updated plan for a goal that is already booked: steps with done work stay (renamed
    if the new plan has the same title), the rest are replaced by the new plan's steps."""
    goal = _own_goal(ctx, goal_id)
    state = _State(ctx, goal)
    current = state.step_states()
    kept = [s for s in current if s.done_minutes > 0]
    wanted = [StepWanted(s.title, s.id) for s in kept]
    kept_titles = {s.title.lower() for s in kept}
    wanted += [
        StepWanted(
            s["title"],
            None,
            min(goal_edit.MAX_STEP_MINUTES, max(15, int(s["est_minutes"]))),
            s.get("description"),
            s.get("source_ref"),
        )
        for s in draft.get("steps", [])
        if s["title"].lower() not in kept_titles
    ]
    try:
        plan = goal_edit.apply_step_edits(current, wanted, uuid.uuid4)
        day = deadline_day or goal.deadline.astimezone(ctx.tz).date()
        if deadline_day is not None:
            goal_edit.check_deadline(deadline_day, ctx.now().date())
    except EditError as error:
        raise ValidationFailedError(str(error)) from error
    budget = draft.get("budget") or goal.budget
    title = " ".join(str(draft.get("title") or goal.title).split())[:300]
    return _save_proposal(ctx, state, plan, title, day, budget, None, "chat")
