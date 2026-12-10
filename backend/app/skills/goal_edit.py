"""
goal_edit.py — Editing a booked plan by hand (Goal page) or from the chat: rename / move / delete / add
steps, change the deadline, hours per day and budget. Pure rules; the service schedules and saves.

  apply_step_edits(current, wanted)  -> the new step list, which ids were removed / added, or EditError
  remaining_minutes(step)            -> work still to do (est - done, never below 0)
  rules_for_hours(focus, hours)      -> scheduler rules that fit about `hours` a day
  rescale_budget(budget, total)      -> the same split (percents) for a new total, in whole rupees
  change_lines(before, after)        -> what changed, in plain words, for the preview card

Safe by design: a step that already has done work can't be deleted (its history stays), titles can't be
empty, a deadline can't be in the past, and every number comes from the user's input or these rules.

Called by: services/goal_edit_service.py
Calls:     skills/scheduler.py (rules, focus session lengths)
Tested in: tests/unit/skills/test_goal_edit.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from app.skills.scheduler import SESSION_MINUTES_BY_FOCUS, FocusLevel, SchedulingRules

MAX_STEPS = 40
MAX_STEP_MINUTES = 100 * 60
MIN_HOURS, MAX_HOURS = 0.25, 12.0


class EditError(ValueError):
    """The edit can't be made as asked; the message says why, in plain words."""


@dataclass(frozen=True)
class StepState:
    id: str
    title: str
    position: int
    est_minutes: int
    done_minutes: int = 0
    description: str | None = None
    size: str = "medium"
    source_ref: dict[str, Any] | None = None


@dataclass(frozen=True)
class StepWanted:
    """One step as the user wants it. `id` None = a new step (then est_minutes is required)."""

    title: str
    id: str | None = None
    est_minutes: int | None = None
    description: str | None = None  # new steps from the chat keep their description and source
    source_ref: dict[str, Any] | None = None


@dataclass
class StepPlan:
    steps: list[StepState]
    removed: list[StepState] = field(default_factory=list)
    added_ids: list[str] = field(default_factory=list)


def size_for(minutes: int) -> str:
    return "small" if minutes <= 60 else "medium" if minutes <= 240 else "large"


def _title(text: str) -> str:
    title = " ".join(text.split())
    if not title:
        raise EditError("Every step needs a title.")
    return title[:300]


def apply_step_edits(current: list[StepState], wanted: list[StepWanted], new_id: Any) -> StepPlan:
    """The steps in the order wanted. Steps left out are removed (only if no work was done on them)."""
    if not wanted:
        raise EditError("A plan needs at least one step.")
    if len(wanted) > MAX_STEPS:
        raise EditError(f"A plan can have at most {MAX_STEPS} steps.")
    by_id = {s.id: s for s in current}
    seen: set[str] = set()
    out: list[StepState] = []
    added: list[str] = []
    for position, w in enumerate(wanted, start=1):
        if w.id is None:
            if w.est_minutes is None or not 15 <= w.est_minutes <= MAX_STEP_MINUTES:
                raise EditError("A new step needs a time between 15 minutes and 100 hours.")
            sid = str(new_id())
            added.append(sid)
            out.append(
                StepState(
                    sid,
                    _title(w.title),
                    position,
                    w.est_minutes,
                    description=w.description,
                    size=size_for(w.est_minutes),
                    source_ref=w.source_ref,
                )
            )
            continue
        if w.id not in by_id:
            raise EditError("A step in the edit doesn't belong to this plan.")
        if w.id in seen:
            raise EditError("A step appears twice.")
        seen.add(w.id)
        old = by_id[w.id]
        est = old.est_minutes if w.est_minutes is None else w.est_minutes
        if not 15 <= est <= MAX_STEP_MINUTES:
            raise EditError("A step's time must be between 15 minutes and 100 hours.")
        if est < old.done_minutes:
            est = old.done_minutes  # never below the work already done
        out.append(
            replace(old, title=_title(w.title), position=position, est_minutes=est, size=size_for(est))
        )
    removed = [s for s in current if s.id not in seen]
    blocked = [s.title for s in removed if s.done_minutes > 0]
    if blocked:
        raise EditError(f"'{blocked[0]}' has work done on it, so it can't be removed. Rename it instead.")
    return StepPlan(out, removed, added)


def remaining_minutes(step: StepState) -> int:
    return max(0, step.est_minutes - step.done_minutes)


def rules_for_hours(focus: FocusLevel, hours_per_day: float) -> SchedulingRules:
    """Sessions of the user's usual length, as many a day as fit `hours_per_day` (at least one)."""
    session = SESSION_MINUTES_BY_FOCUS[focus]
    hours = min(MAX_HOURS, max(MIN_HOURS, hours_per_day))
    if hours * 60 < session:
        session = max(15, int(hours * 60))
    per_day = max(1, math.floor(hours * 60 / session))
    return SchedulingRules(
        session_minutes=session, min_session_minutes=min(30, session), max_sessions_per_day=per_day
    )


def check_deadline(deadline: date, today: date) -> None:
    if deadline <= today:
        raise EditError("The new deadline must be after today.")


def rescale_budget(budget: dict[str, Any] | None, total_inr: int) -> dict[str, Any]:
    """Same lines and percents, new total. Rounding goes to the last line so the parts add up."""
    if total_inr < 0 or total_inr > 10**10:
        raise EditError("Please enter a budget between ₹0 and ₹1,000 crore.")
    lines = list((budget or {}).get("lines") or [])
    per_person = bool((budget or {}).get("per_person", False))
    if not lines:
        return {"total_inr": total_inr, "per_person": per_person, "lines": []}
    amounts = [total_inr * int(line["percent"]) // 100 for line in lines]
    amounts[-1] += total_inr - sum(amounts)
    out = [
        {"label": str(line["label"]), "percent": int(line["percent"]), "amount_inr": amount}
        for line, amount in zip(lines, amounts, strict=True)
    ]
    return {"total_inr": total_inr, "per_person": per_person, "lines": out}


def inr(amount: int) -> str:
    """₹2,50,000 (Indian grouping)."""
    text = str(abs(int(amount)))
    if len(text) > 3:
        head, tail = text[:-3], text[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        text = ",".join(groups) + "," + tail
    return f"₹{text}"


def _day(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def change_lines(
    before: dict[str, Any], after: dict[str, Any], plan: StepPlan | None, hours_per_day: float | None
) -> list[str]:
    """Plain-English list of what the edit changes (shown before the user approves)."""
    lines: list[str] = []
    if before.get("title") != after.get("title"):
        lines.append(f"Renamed the goal to '{after['title']}'.")
    if before.get("deadline") != after.get("deadline"):
        lines.append(f"Deadline {_day(before['deadline'])} → {_day(after['deadline'])}.")
    if hours_per_day:
        lines.append(f"About {hours_per_day:g} h a day for this goal.")
    b_total = (before.get("budget") or {}).get("total_inr")
    a_total = (after.get("budget") or {}).get("total_inr")
    if a_total is not None and a_total != b_total:
        lines.append(f"Budget {inr(b_total) if b_total is not None else 'not set'} → {inr(a_total)}.")
    if plan is not None:
        old = {s.id: s for s in before.get("steps", [])}
        for s in plan.steps:
            prev = old.get(s.id)
            if prev is None:
                lines.append(f"Added '{s.title}'.")
            elif prev.title != s.title:
                lines.append(f"Renamed '{prev.title}' to '{s.title}'.")
            elif prev.est_minutes != s.est_minutes:
                lines.append(f"'{s.title}': {prev.est_minutes} → {s.est_minutes} min.")
        for s in plan.removed:
            lines.append(f"Removed '{s.title}'.")
        kept = [s.id for s in plan.steps if s.id in old]
        was = [s.id for s in sorted(old.values(), key=lambda x: x.position) if s.id in set(kept)]
        if kept != was:
            lines.append("Changed the order of the steps.")
    return lines
