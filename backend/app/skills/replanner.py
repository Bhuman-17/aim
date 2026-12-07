"""
replanner.py — Re-books planned work when life changes: a new event clashes, or a session was missed.

Called by: services/replan_service.py
Calls:     skills/time_block.py, skills/conflict_checker.py, skills/scheduler.py (consume_slot)
Tested in: tests/unit/skills/test_replanner.py (incl. property tests on random calendars)

Rules it guarantees (each one has a test):
  1. Only the sessions that clash (or were missed) change, plus - only when step order leaves no room -
     at most MAX_CASCADE of the same goal's later sessions, which shift along in order (rule 3b).
     Nothing else moves.
  2. New blocks never overlap each other, the event, or any busy time (they only use the free slots given).
  3. Step order is kept: a re-booked session of step N starts after every unmoved session of an earlier
     step of the same goal ends, and ends before the first unmoved session of a later step starts.
     3c. Exception: when keeping order would need more than MAX_CASCADE other sessions to shift (a packed
     calendar), the work goes to the earliest free time after its earlier steps instead, and the change
     is marked `order_relaxed` so the user is told. One relaxed session beats moving the whole plan.
  4. Nothing is booked after the goal's deadline (or before "now").
  5. A short event (< 20 min, see conflict_checker) SHORTENS the session instead of moving it; the cut
     minutes are re-booked.
  6. Work already done in a session that was interrupted is kept (`kept`) and never booked again.
  7. Pinned sessions are never moved ("keep").
  8. Minutes are conserved: original = kept + new blocks + unplaced. Unplaced minutes are reported,
     never dropped silently.
  9. At most `max_sessions_per_day` sessions per goal per day, counting the sessions that stay.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app.skills.conflict_checker import PlannedSession, find_conflicts
from app.skills.scheduler import SHORTEST_SESSION_MINUTES, consume_slot
from app.skills.time_block import TimeBlock, merge_blocks

BREAK_MINUTES = 10
MAX_CASCADE = 3  # rule 3b/3c: at most this many later sessions shift to keep one piece of work in order


@dataclass(frozen=True)
class GoalSession:
    """A planned session with what the re-planner needs to keep order: its goal and step position."""

    session_id: str
    step_id: str
    goal_id: str
    order: int  # the step's position in the goal
    block: TimeBlock
    is_flexible: bool = True


@dataclass(frozen=True)
class SessionChange:
    session_id: str
    step_id: str
    goal_id: str
    action: str  # "move" | "shorten" | "keep" | "rebook" (missed / partial work)
    before: TimeBlock
    kept: TimeBlock | None = None  # the part of the original that stays (done work, or the shortened piece)
    new_blocks: tuple[TimeBlock, ...] = ()
    minutes_done: int = 0
    unplaced_minutes: int = 0
    order_relaxed: bool = False  # rule 3c: now ends after a later step's session starts


@dataclass
class ReplanResult:
    changes: list[SessionChange] = field(default_factory=list)

    @property
    def leftover_minutes(self) -> int:
        return sum(c.unplaced_minutes for c in self.changes)

    @property
    def fits(self) -> bool:
        return self.leftover_minutes == 0

    @property
    def moved_count(self) -> int:
        return sum(1 for c in self.changes if c.action != "keep")


@dataclass(frozen=True)
class _Work:
    """Minutes of one session that need a new home."""

    session: GoalSession
    action: str
    minutes: int
    kept: TimeBlock | None
    minutes_done: int


# (session, its work - or None for a freed later session -, its new blocks)
_Placement = tuple[GoalSession, _Work | None, list[TimeBlock]]


def replan_for_event(
    event: TimeBlock | Sequence[TimeBlock],
    sessions: list[GoalSession],
    free_slots: list[TimeBlock],
    deadlines: dict[str, datetime],
    now: datetime,
    max_sessions_per_day: int = 2,
) -> ReplanResult:
    """Move / shorten the sessions that clash with `event` (one block, or every occurrence of a
    repeating event). `free_slots` must already exclude the event."""
    blocks = [event] if isinstance(event, TimeBlock) else list(event)
    by_id = {s.session_id: s for s in sessions}
    planned = [PlannedSession(s.session_id, s.step_id, s.block, s.is_flexible) for s in sessions]
    work: list[_Work] = []
    keeps: list[SessionChange] = []
    seen: set[str] = set()
    for block in sorted(blocks):
        for conflict in find_conflicts(block, planned, now):
            session = by_id[conflict.session.session_id]
            if session.session_id in seen:  # two occurrences touch one session: handle it once
                continue
            seen.add(session.session_id)
            if conflict.action == "keep":
                keeps.append(
                    SessionChange(
                        session.session_id,
                        session.step_id,
                        session.goal_id,
                        "keep",
                        session.block,
                        kept=session.block,
                    )
                )
            elif conflict.action == "shorten" and conflict.minutes_done == 0:
                kept = _longest_piece_outside(session.block, block)
                if kept is None:  # the event covers the whole session: move it instead
                    work.append(_moving(session, conflict.minutes_done))
                else:
                    work.append(_Work(session, "shorten", session.block.minutes - kept.minutes, kept, 0))
            else:
                work.append(_moving(session, conflict.minutes_done))
    result = _rebook(work, sessions, free_slots, deadlines, now, max_sessions_per_day)
    result.changes = keeps + result.changes
    return result


def rebook_missed(
    missed: list[tuple[GoalSession, int]],
    sessions: list[GoalSession],
    free_slots: list[TimeBlock],
    deadlines: dict[str, datetime],
    now: datetime,
    max_sessions_per_day: int = 2,
) -> ReplanResult:
    """Find new time for work that was missed: (session, minutes still to do) for each."""
    work = [_Work(session, "rebook", minutes, None, 0) for session, minutes in missed if minutes > 0]
    return _rebook(work, sessions, free_slots, deadlines, now, max_sessions_per_day)


def _moving(session: GoalSession, minutes_done: int) -> _Work:
    kept = None
    if minutes_done > 0:
        kept = TimeBlock(session.block.start, session.block.start + timedelta(minutes=minutes_done))
    return _Work(session, "move", session.block.minutes - minutes_done, kept, minutes_done)


def _longest_piece_outside(block: TimeBlock, event: TimeBlock) -> TimeBlock | None:
    pieces = []
    if block.start < event.start:
        pieces.append(TimeBlock(block.start, min(event.start, block.end)))
    if event.end < block.end:
        pieces.append(TimeBlock(max(event.end, block.start), block.end))
    return max(pieces, key=lambda p: p.minutes, default=None)


def _rebook(
    work: list[_Work],
    sessions: list[GoalSession],
    free_slots: list[TimeBlock],
    deadlines: dict[str, datetime],
    now: datetime,
    max_per_day: int,
) -> ReplanResult:
    moving_ids = {w.session.session_id for w in work}
    staying = [s for s in sessions if s.session_id not in moving_ids]
    slots = sorted(free_slots)
    per_day: dict[tuple[str, date], int] = {}
    for s in staying:
        per_day[(s.goal_id, s.block.start.date())] = per_day.get((s.goal_id, s.block.start.date()), 0) + 1
    for w in work:
        if w.kept is not None:  # the kept piece still occupies its day
            key = (w.session.goal_id, w.kept.start.date())
            per_day[key] = per_day.get(key, 0) + 1

    placed_end: dict[tuple[str, int], datetime] = {}  # (goal, order) -> end of the last new block
    result = ReplanResult()

    def record(
        session: GoalSession, w: _Work | None, blocks: list[TimeBlock], unplaced: int, relaxed: bool = False
    ) -> None:
        if blocks:
            key = (session.goal_id, session.order)
            placed_end[key] = max([placed_end.get(key, blocks[-1].end)] + [b.end for b in blocks])
        result.changes.append(
            SessionChange(
                session_id=session.session_id,
                step_id=session.step_id,
                goal_id=session.goal_id,
                action=w.action if w else "move",
                before=session.block,
                kept=w.kept if w else None,
                new_blocks=tuple(blocks),
                minutes_done=w.minutes_done if w else 0,
                unplaced_minutes=unplaced,
                order_relaxed=relaxed,
            )
        )

    for w in sorted(work, key=lambda w: (w.session.goal_id, w.session.order, w.session.block.start)):
        s = w.session
        deadline = deadlines.get(s.goal_id, datetime.max.replace(tzinfo=now.tzinfo))
        lo = max([now] + [x.block.end for x in staying if x.goal_id == s.goal_id and x.order < s.order])
        lo = max([lo] + [end for (g, o), end in placed_end.items() if g == s.goal_id and o < s.order])
        if w.kept is not None:
            lo = max(lo, w.kept.end)
        later = [x for x in staying if x.goal_id == s.goal_id and x.order > s.order]
        tail = _cascade_tail(later, lo)
        # Rule 9: the kept piece and its rest on the same day are still ONE session: free its count for
        # the placement, and put it back below if no new block lands on that day.
        own_day = (s.goal_id, w.kept.start.date()) if w.kept is not None else None
        if own_day is not None:
            per_day[own_day] -= 1

        # Rule 3 / 3b: keep order, freeing 0, 1, ... MAX_CASCADE of the next sessions; first full fit wins.
        attempt = None
        for k in range(min(len(tail), MAX_CASCADE) + 1):
            attempt = _try_in_order(w, tail, k, later, deadline, lo, slots, per_day, max_per_day)
            if attempt is not None:
                break
        if attempt is not None:
            placements, slots[:], per_day = attempt
            for current, current_work, blocks in placements:
                if current_work is None:
                    staying.remove(current)
                    if blocks == [current.block]:  # landed back on its own place: not a change
                        staying.append(current)
                        continue
                record(current, current_work, blocks, 0)
            own_blocks = placements[0][2]
        else:
            # Rule 3c: keeping order would move the whole plan -> earliest free time before the deadline.
            own_blocks, unplaced = _place(w.minutes, slots, lo, deadline, s.goal_id, per_day, max_per_day)
            first_later = min((x.block.start for x in later), default=deadline)
            relaxed = bool(own_blocks) and own_blocks[-1].end > first_later
            record(s, w, own_blocks, unplaced, relaxed)
        if own_day is not None and all(b.start.date() != own_day[1] for b in own_blocks):
            per_day[own_day] = per_day.get(own_day, 0) + 1
    return result


def _try_in_order(
    w: _Work,
    tail: list[GoalSession],
    k: int,
    later: list[GoalSession],
    deadline: datetime,
    lo: datetime,
    slots: list[TimeBlock],
    per_day: dict[tuple[str, date], int],
    max_per_day: int,
) -> tuple[list[_Placement], list[TimeBlock], dict[tuple[str, date], int]] | None:
    """Free the first k tail sessions and place the work, then each freed session, in order.

    Returns (placements, new slots, new per-day counts) when everything fits in full, else None.
    Works on copies, so a failed attempt changes nothing.
    """
    freed, rest = tail[:k], tail[k:]
    trial_slots = merge_blocks([*slots, *(f.block for f in freed)])
    trial_per_day = dict(per_day)
    for f in freed:
        trial_per_day[(f.goal_id, f.block.start.date())] -= 1
    hard_hi = min([x.block.start for x in later if x not in tail] + [deadline])
    hi = min(rest[0].block.start, hard_hi) if rest else hard_hi
    placements: list[_Placement] = []
    cursor = lo
    for current, current_work in [(w.session, w), *((f, None) for f in freed)]:
        minutes = current_work.minutes if current_work else current.block.minutes
        goal = w.session.goal_id
        blocks, unplaced = _place(minutes, trial_slots, cursor, hi, goal, trial_per_day, max_per_day)
        if unplaced > 0:
            return None
        placements.append((current, current_work, blocks))
        cursor = blocks[-1].end if blocks else cursor
    return placements, trial_slots, trial_per_day


def _cascade_tail(later: list[GoalSession], lo: datetime) -> list[GoalSession]:
    """The later-step sessions that may shift: in plan order, up to the first pinned one."""
    tail: list[GoalSession] = []
    for x in sorted(later, key=lambda x: (x.order, x.block.start)):
        if x.block.start < lo:
            continue
        if not x.is_flexible:
            break
        tail.append(x)
    return tail


def _place(
    minutes: int,
    slots: list[TimeBlock],
    lo: datetime,
    hi: datetime,
    goal_id: str,
    per_day: dict[tuple[str, date], int],
    max_per_day: int,
) -> tuple[list[TimeBlock], int]:
    """Earliest placement in [lo, hi]: the whole length if a slot can hold it, else pieces >= 15 min."""
    blocks: list[TimeBlock] = []
    remaining = minutes
    while remaining > 0:
        found = _find(remaining, remaining, slots, lo, hi, goal_id, per_day, max_per_day)
        if found is None and remaining > SHORTEST_SESSION_MINUTES:
            found = _find(SHORTEST_SESSION_MINUTES, remaining, slots, lo, hi, goal_id, per_day, max_per_day)
        if found is None:
            break
        index, block = found
        consume_slot(slots, index, block, BREAK_MINUTES)
        key = (goal_id, block.start.date())
        per_day[key] = per_day.get(key, 0) + 1
        blocks.append(block)
        remaining -= block.minutes
        lo = block.end
    return blocks, remaining


def _find(
    at_least: int,
    at_most: int,
    slots: list[TimeBlock],
    lo: datetime,
    hi: datetime,
    goal_id: str,
    per_day: dict[tuple[str, date], int],
    max_per_day: int,
) -> tuple[int, TimeBlock] | None:
    for index, slot in enumerate(slots):
        start = max(slot.start, lo)
        end_limit = min(slot.end, hi)
        if end_limit <= start:
            continue
        available = int((end_limit - start).total_seconds() // 60)
        if available < at_least:
            continue
        if per_day.get((goal_id, start.date()), 0) >= max_per_day:
            continue
        return index, TimeBlock(start, start + timedelta(minutes=min(available, at_most)))
    return None
