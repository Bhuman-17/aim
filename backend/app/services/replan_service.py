"""
replan_service.py — When life changes, re-books the affected work and keeps a record that can be undone.

Called by: services/calendar_service.py (after an event is added or moved), services/chat_service.py
           (ChatReplanner: "clear my day", "I missed two days"),
           api/routes/plan_change_routes.py, api/routes/session_routes.py
Calls:     skills/replanner.py, services/calendar_service.py (free time),
           repositories/work_session_repository.py, repositories/plan_change_repository.py,
           repositories/user_repository.py, repositories/notification_repository.py,
           skills/autonomy.py
Tested in: tests/unit/services/test_replan_service.py (pure helpers), tests/integration (database)

Flow:
  1. Something changes: an event clashes with planned sessions, or a session is marked missed/partial,
     or the user says so in chat (clear_today(), clear_days(), respread_missed()).
  2. The replanner skill works out the new times (only the affected sessions move).
  3. A `plan_changes` row stores `before` (the sessions as they were) and `after` (the proposal).
  4. The user's autonomy (skills/autonomy.py) decides: assistant / co-pilot -> status "proposed",
     the user approves or rejects it; autopilot -> applied at once when every moved session is
     30 minutes or less (bigger moves are proposed), with a notification and Undo.
  5. Undo puts every session back exactly as `before` says and deletes the sessions the change created.
Approving checks the proposal isn't stale (sessions changed, or the new times are now busy).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.user_context import UserContext
from app.models.notification import Notification
from app.models.plan_change import PlanChange, PlanChangeStatus
from app.models.work_session import WorkSession, WorkSessionStatus
from app.repositories import (
    goal_repository,
    notification_repository,
    plan_change_repository,
    user_repository,
    work_session_repository,
)
from app.repositories.work_session_repository import SessionInPlan
from app.schemas.replan_schemas import (
    PlanChangeItem,
    PlanChangeOut,
    SessionMark,
    SessionMove,
    SessionUpdatedOut,
    TimeRange,
    WorkSessionOut,
)
from app.services import calendar_service
from app.skills.autonomy import Autonomy, Decision, decide
from app.skills.replanner import GoalSession, ReplanResult, rebook_missed, replan_for_event
from app.skills.time_block import TimeBlock

MIN_FREE_MINUTES = 15
MISSED_LOOKBACK_DAYS = 7  # "I missed two days": missed sessions this far back are re-spread


# ---------- turning things changed into proposals ----------


def replan_after_event(ctx: UserContext, events: list[TimeBlock], title: str) -> PlanChangeOut | None:
    """Called after an event is added or moved: its block, or every occurrence of a repeating event.
    None when it clashes with no planned session."""
    now = ctx.now()
    rows = work_session_repository.list_open_sessions_in_plans(ctx.db, ctx.user_id, now)
    local = [TimeBlock(e.start.astimezone(ctx.tz), e.end.astimezone(ctx.tz)) for e in events]
    clashing = [r for r in rows if any(_block(ctx, r).overlaps(e) for e in local)]
    if not clashing:
        return None
    result = replan_for_event(
        local,
        [_goal_session(ctx, r) for r in rows],
        _free(ctx, rows, {r.session.id for r in clashing}),
        {str(r.goal_id): r.deadline.astimezone(ctx.tz) for r in rows},
        now,
        _max_per_day(ctx),
    )
    return _record(ctx, rows, result, f"“{title}” clashed with your plan")


def clear_today(ctx: UserContext, reason: str = "You cleared the rest of today") -> PlanChangeOut | None:
    """ "I'm sick, clear everything": every session left today moves to free time after today.
    None when nothing is planned for the rest of today."""
    today = ctx.now().date()
    return clear_days(ctx, today, today, reason)


def clear_days(
    ctx: UserContext, first: date, last: date, reason: str | None = None, only: Sequence[date] = ()
) -> PlanChangeOut | None:
    """ "I'm sick Tue–Wed, reshuffle everything": every session still ahead from `first` to `last`
    (both included) moves to free time after `last`. `only`: just those days ("off Tue and
    Thu"), the days between stay as they are. None when nothing is planned on those days."""
    now = ctx.now()
    start = max(now, datetime.combine(first, time.min, tzinfo=ctx.tz))
    end = datetime.combine(last + timedelta(days=1), time.min, tzinfo=ctx.tz)
    if end <= start:
        return None
    midnights = [datetime.combine(d, time.min, tzinfo=ctx.tz) for d in only]
    off = [TimeBlock(max(now, m), m + timedelta(days=1)) for m in midnights if m + timedelta(days=1) > now]
    off = off or [TimeBlock(start, end)]
    rows = work_session_repository.list_open_sessions_in_plans(ctx.db, ctx.user_id, now)
    cleared = [r for r in rows if any(_block(ctx, r).overlaps(o) for o in off)]
    if not cleared:
        return None
    free = [
        TimeBlock(max(b.start, end), b.end)
        for b in _free(ctx, rows, {r.session.id for r in cleared})
        if b.end - max(b.start, end) >= timedelta(minutes=MIN_FREE_MINUTES)
    ]
    result = replan_for_event(
        off,
        [_goal_session(ctx, r) for r in rows],
        free,
        {str(r.goal_id): r.deadline.astimezone(ctx.tz) for r in rows},
        now,
        _max_per_day(ctx),
    )
    if not result.changes:
        return None
    if reason is None and only:
        reason = "You're off " + ", ".join(f"{d:%a %d %b}" for d in only)
    elif reason is None:
        reason = f"You're off {first:%a %d %b}" + (f" to {last:%a %d %b}" if last != first else "")
    return _record(ctx, rows, result, reason)


def respread_missed(
    ctx: UserContext, goal_ids: set[uuid.UUID] | None = None, reason: str | None = None
) -> PlanChangeOut | None:
    """ "I missed two days": finds new time for the work of every session missed (or partly done) in
    the last week that no change has re-booked yet. None when there is nothing to re-spread.
    `goal_ids` limits it to some plans (the life-balance fix: only the area that is slipping)."""
    now = ctx.now()
    since = now - timedelta(days=MISSED_LOOKBACK_DAYS)
    done = plan_change_repository.rebooked_session_ids(ctx.db, ctx.user_id, since - timedelta(days=7))
    missed = [
        r
        for r in work_session_repository.list_missed_sessions_in_plans(ctx.db, ctx.user_id, since, now)
        if str(r.session.id) not in done
        and _minutes(r.session) - (r.session.actual_minutes or 0) > 0
        and (goal_ids is None or r.goal_id in goal_ids)
    ]
    if not missed:
        return None
    rows = work_session_repository.list_open_sessions_in_plans(ctx.db, ctx.user_id, now)
    result = rebook_missed(
        [(_goal_session(ctx, r), _minutes(r.session) - (r.session.actual_minutes or 0)) for r in missed],
        [_goal_session(ctx, r) for r in rows],
        _free(ctx, rows, set()),
        {str(r.goal_id): r.deadline.astimezone(ctx.tz) for r in [*rows, *missed]},
        now,
        _max_per_day(ctx),
    )
    if not result.changes:
        return None
    count = len(missed)
    return _record(
        ctx, [*rows, *missed], result, reason or f"{count} missed session{'s' if count != 1 else ''}"
    )


def mark_session(ctx: UserContext, session_id: uuid.UUID, mark: SessionMark) -> SessionUpdatedOut:
    row = work_session_repository.get_session_in_plan(ctx.db, session_id)
    if row is None or row.session.user_id != ctx.user_id:
        raise NotFoundError("Session")
    session = row.session
    planned = _minutes(session)
    if mark.status == "done":
        session.actual_minutes = mark.actual_minutes if mark.actual_minutes is not None else planned
    elif mark.status == "missed":
        session.actual_minutes = 0
    else:
        assert mark.actual_minutes is not None
        if mark.actual_minutes >= planned:
            raise ValidationFailedError("That's the whole session: mark it as done instead.")
        session.actual_minutes = mark.actual_minutes
    session.status = mark.status
    ctx.db.flush()

    change = None
    still_to_do = planned - (session.actual_minutes or 0)
    if mark.status != "done" and still_to_do > 0:
        now = ctx.now()
        rows = work_session_repository.list_open_sessions_in_plans(ctx.db, ctx.user_id, now)
        missed = _goal_session(ctx, row)
        result = rebook_missed(
            [(missed, still_to_do)],
            [_goal_session(ctx, r) for r in rows],
            _free(ctx, rows, set()),
            {str(r.goal_id): r.deadline.astimezone(ctx.tz) for r in [*rows, row]},
            now,
            _max_per_day(ctx),
        )
        verb = "missed" if mark.status == "missed" else "partly done"
        change = _record(ctx, [*rows, row], result, f"“{row.step_title}” was {verb}")
    return SessionUpdatedOut(session=WorkSessionOut.model_validate(session), plan_change=change)


def move_session(ctx: UserContext, session_id: uuid.UUID, move: SessionMove) -> SessionUpdatedOut:
    """A drag or resize by the user: they chose this time, so the session is pinned there."""
    row = work_session_repository.get_session_in_plan(ctx.db, session_id)
    if row is None or row.session.user_id != ctx.user_id:
        raise NotFoundError("Session")
    if row.session.status != WorkSessionStatus.PLANNED:
        raise ValidationFailedError("Only planned sessions can be moved.")
    row.session.starts_at = move.starts_at
    row.session.ends_at = move.ends_at
    row.session.is_pinned = True
    ctx.db.flush()
    return SessionUpdatedOut(session=WorkSessionOut.model_validate(row.session))


# ---------- approve / reject / undo ----------


def get_change(ctx: UserContext, change_id: uuid.UUID) -> PlanChangeOut:
    return _out(_load(ctx, change_id))


def approve(ctx: UserContext, change_id: uuid.UUID) -> PlanChangeOut:
    change = _load(ctx, change_id)
    if change.status != PlanChangeStatus.PROPOSED:
        raise ValidationFailedError("This change was already decided.")
    _apply(ctx, change)
    return _out(change)


def reject(ctx: UserContext, change_id: uuid.UUID) -> PlanChangeOut:
    change = _load(ctx, change_id)
    if change.status != PlanChangeStatus.PROPOSED:
        raise ValidationFailedError("This change was already decided.")
    change.status = PlanChangeStatus.REJECTED
    ctx.db.flush()
    return _out(change)


def undo(ctx: UserContext, change_id: uuid.UUID) -> PlanChangeOut:
    change = _load(ctx, change_id)
    if change.status != PlanChangeStatus.APPLIED:
        raise ValidationFailedError("Only an applied change can be undone.")
    created = [uuid.UUID(i) for item in change.after for i in item.get("created_ids", [])]
    work_session_repository.delete_sessions(ctx.db, created)
    by_id = {s.id: s for s in work_session_repository.get_sessions(ctx.db, _before_ids(change))}
    for snap in change.before:
        session = by_id.get(uuid.UUID(snap["session_id"]))
        if session is None:
            continue  # deleted since (e.g. its goal was archived): nothing to put back
        session.starts_at = datetime.fromisoformat(snap["starts_at"])
        session.ends_at = datetime.fromisoformat(snap["ends_at"])
        session.status = snap["status"]
        session.actual_minutes = snap["actual_minutes"]
    change.status = PlanChangeStatus.UNDONE
    ctx.db.flush()
    return _out(change)


# ---------- helpers ----------


def _record(ctx: UserContext, rows: list[SessionInPlan], result: ReplanResult, reason: str) -> PlanChangeOut:
    by_id = {str(r.session.id): r for r in rows}
    changed = result.changes
    goal_ids = {c.goal_id for c in changed}
    change = plan_change_repository.add_change(
        ctx.db,
        PlanChange(
            goal_id=uuid.UUID(goal_ids.pop()) if len(goal_ids) == 1 else None,
            requested_by=ctx.user_id,
            reason=reason,
            before=[_snapshot(by_id[c.session_id].session) for c in changed],
            after=[
                PlanChangeItem(
                    session_id=c.session_id,
                    title=by_id[c.session_id].step_title,
                    action=c.action,
                    before=_range(c.before),
                    kept=_range(c.kept) if c.kept else None,
                    new=[_range(b) for b in c.new_blocks],
                    minutes_done=c.minutes_done,
                    unplaced_minutes=c.unplaced_minutes,
                    order_relaxed=c.order_relaxed,
                ).model_dump(mode="json")
                for c in changed
            ],
            status=PlanChangeStatus.PROPOSED,
        ),
    )
    # Nothing to decide (only pinned sessions clash), or Autopilot and every move is small: apply now.
    moved = [c.before.minutes for c in changed if c.action != "keep"]
    if decide(_autonomy(ctx), moved) == Decision.APPLY:
        _apply(ctx, change)
        if moved:
            _notify_autopilot(ctx, change, reason)
    return _out(change)


def _notify_autopilot(ctx: UserContext, change: PlanChange, reason: str) -> None:
    titles = [item["title"] for item in change.after if item.get("action") != "keep"]
    first = change.after[0]
    new = first.get("new") or []
    when = f" to {_dt(new[0]['starts_at']).astimezone(ctx.tz):%a %H:%M}" if new else ""
    title = (
        f"Autopilot moved {titles[0]}{when}"
        if len(titles) == 1
        else f"Autopilot moved {len(titles)} sessions"
    )
    notification_repository.add(
        ctx.db,
        Notification(
            user_id=ctx.user_id,
            kind="autopilot_moved",
            title=title[:200],
            body=f"Because: {reason}. Tap Undo to put it back."[:1000],
            plan_change_id=change.id,
        ),
    )


def _apply(ctx: UserContext, change: PlanChange) -> None:
    sessions = {s.id: s for s in work_session_repository.get_sessions(ctx.db, _before_ids(change))}
    _check_not_stale(ctx, change, sessions)
    after: list[dict[str, Any]] = []
    for item in change.after:
        session = sessions[uuid.UUID(item["session_id"])]
        new = [(_dt(r["starts_at"]), _dt(r["ends_at"])) for r in item["new"]]
        created: list[WorkSession] = []
        action = item["action"]
        if action == "keep" or (action == "move" and not new and not item["kept"]):
            pass  # pinned, or no free time found: the session stays where it is (the card says so)
        elif action == "rebook":
            created = _create(ctx, session, new)
        elif item["kept"]:
            session.starts_at, session.ends_at = _dt(item["kept"]["starts_at"]), _dt(item["kept"]["ends_at"])
            if item["minutes_done"] > 0:  # interrupted mid-way: the part done is saved as done
                session.status = WorkSessionStatus.DONE
                session.actual_minutes = item["minutes_done"]
            created = _create(ctx, session, new)
        else:  # plain move: the session itself goes to the first new block, extra pieces are new sessions
            session.starts_at, session.ends_at = new[0]
            created = _create(ctx, session, new[1:])
        after.append({**item, "created_ids": [str(s.id) for s in created]})
    change.after = after
    change.status = PlanChangeStatus.APPLIED
    change.applied_at = ctx.now()
    ctx.db.flush()


def _check_not_stale(ctx: UserContext, change: PlanChange, sessions: dict[uuid.UUID, WorkSession]) -> None:
    for snap in change.before:
        s = sessions.get(uuid.UUID(snap["session_id"]))
        if s is None or s.starts_at != _dt(snap["starts_at"]) or s.status != snap["status"]:
            raise ConflictError("Your calendar changed since this was suggested. Please try again.")
    new_blocks = [TimeBlock(_dt(r["starts_at"]), _dt(r["ends_at"])) for i in change.after for r in i["new"]]
    if not new_blocks:
        return
    start, end = min(b.start for b in new_blocks), max(b.end for b in new_blocks)
    involved = set(sessions)
    busy = calendar_service.busy_blocks(ctx, start, end, exclude_session_ids=involved)
    if any(b.overlaps(x) for b in new_blocks for x in busy):
        raise ConflictError("Your calendar changed since this was suggested. Please try again.")


def _create(
    ctx: UserContext, like: WorkSession, blocks: list[tuple[datetime, datetime]]
) -> list[WorkSession]:
    return work_session_repository.add_sessions(
        ctx.db,
        [WorkSession(step_id=like.step_id, user_id=ctx.user_id, starts_at=s, ends_at=e) for s, e in blocks],
    )


def _free(ctx: UserContext, rows: list[SessionInPlan], moving: set[uuid.UUID]) -> list[TimeBlock]:
    now = ctx.now()
    horizon = max([now + timedelta(days=1)] + [r.deadline.astimezone(ctx.tz) for r in rows])
    return calendar_service.free_blocks(ctx, now, horizon, MIN_FREE_MINUTES, exclude_session_ids=moving)


def _goal_session(ctx: UserContext, row: SessionInPlan) -> GoalSession:
    return GoalSession(
        session_id=str(row.session.id),
        step_id=str(row.session.step_id),
        goal_id=str(row.goal_id),
        order=row.position,
        block=_block(ctx, row),
        is_flexible=not row.session.is_pinned,
    )


def _block(ctx: UserContext, row: SessionInPlan) -> TimeBlock:
    return TimeBlock(row.session.starts_at.astimezone(ctx.tz), row.session.ends_at.astimezone(ctx.tz))


def _minutes(session: WorkSession) -> int:
    return int((session.ends_at - session.starts_at).total_seconds() // 60)


def _max_per_day(ctx: UserContext) -> int:
    prefs = user_repository.get_preferences(ctx.db, ctx.user_id)
    return prefs.max_sessions_per_day if prefs else 2


def _autonomy(ctx: UserContext) -> str:
    prefs = user_repository.get_preferences(ctx.db, ctx.user_id)
    return prefs.autonomy if prefs else Autonomy.COPILOT


def _load(ctx: UserContext, change_id: uuid.UUID) -> PlanChange:
    change = plan_change_repository.get_change(ctx.db, change_id)
    if change is None or change.requested_by != ctx.user_id:
        raise NotFoundError("Plan change")
    return change


def _before_ids(change: PlanChange) -> list[uuid.UUID]:
    return [uuid.UUID(s["session_id"]) for s in change.before]


def _snapshot(s: WorkSession) -> dict[str, Any]:
    return {
        "session_id": str(s.id),
        "starts_at": s.starts_at.isoformat(),
        "ends_at": s.ends_at.isoformat(),
        "status": s.status,
        "actual_minutes": s.actual_minutes,
    }


def _range(b: TimeBlock) -> TimeRange:
    return TimeRange(starts_at=b.start, ends_at=b.end)


def list_for_goal(ctx: UserContext, goal_id: uuid.UUID) -> list[PlanChangeOut]:
    """Re-plans that touched this plan (its own, or a shared re-plan that moved one of its sessions),
    newest first: the plan page's Changes tab."""
    if goal_repository.get_goal(ctx.db, goal_id) is None:
        raise NotFoundError("Goal")
    return [_out(c) for c in plan_change_repository.list_for_goal(ctx.db, goal_id)]


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _out(change: PlanChange) -> PlanChangeOut:
    items = [PlanChangeItem.model_validate(i) for i in change.after]
    leftover = sum(i.unplaced_minutes for i in items)
    return PlanChangeOut(
        id=change.id,
        status=change.status,
        reason=change.reason,
        items=items,
        fits=leftover == 0,
        leftover_minutes=leftover,
        created_at=change.created_at,
    )
