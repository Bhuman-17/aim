"""
replanner.py — Re-books planned work when life changes: a new event clashes, or a session was missed.

Called by: services/replan_service.py
Calls:     skills/time_block.py, skills/conflict_checker.py, skills/scheduler.py (consume_slot)
Tested in: tests/unit/skills/test_replanner.py (incl. property tests on random calendars)

Rules it guarantees (each one has a test):
  1. Only the sessions that clash (or were missed) change, plus - only when step order leaves no room -
     the same goal's later sessions, which shift along in order (rule 3b). Nothing else moves.
  2. New blocks never overlap each other, the event, or any busy time (they only use the free slots given).
  3. Step order is kept: a re-booked session of step N starts after every unmoved session of an earlier
     step of the same goal ends, and ends before the first unmoved session of a later step starts.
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

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app.skills.conflict_checker import PlannedSession, find_conflicts
from app.skills.scheduler import SHORTEST_SESSION_MINUTES, consume_slot
from app.skills.time_block import TimeBlock, merge_blocks

BREAK_MINUTES = 10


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


def replan_for_event(
    event: TimeBlock,
    sessions: list[GoalSession],
    free_slots: list[TimeBlock],
    deadlines: dict[str, datetime],
    now: datetime,
    max_sessions_per_day: int = 2,
) -> ReplanResult:
    """Move / shorten the sessions that clash with `event`. `free_slots` must already exclude the event."""
    by_id = {s.session_id: s for s in sessions}
    planned = [PlannedSession(s.session_id, s.step_id, s.block, s.is_flexible) for s in sessions]
    work: list[_Work] = []
    keeps: list[SessionChange] = []
    for conflict in find_conflicts(event, planned, now):
        session = by_id[conflict.session.session_id]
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
            kept = _longest_piece_outside(session.block, event)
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

    def record(session: GoalSession, w: _Work | None, blocks: list[TimeBlock], unplaced: int) -> None:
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
        hard_hi = min([x.block.start for x in later if x not in tail] + [deadline])
        # Rule 3b: if the next steps' sessions block the way, free them one at a time (in order) until
        # the work fits; each freed session is then placed right after the work before it.
        queue: list[tuple[GoalSession, _Work | None]] = [(s, w)]
        cursor = lo
        while queue:
            current, current_work = queue[0]
            minutes = current_work.minutes if current_work else current.block.minutes
            hi = min(tail[0].block.start, hard_hi) if tail else hard_hi
            trial_slots, trial_per_day = list(slots), dict(per_day)
            blocks, unplaced = _place(minutes, trial_slots, cursor, hi, s.goal_id, trial_per_day, max_per_day)
            if unplaced > 0 and tail:
                freed = tail.pop(0)
                staying.remove(freed)
                per_day[(freed.goal_id, freed.block.start.date())] -= 1
                slots[:] = merge_blocks([*slots, freed.block])
                queue.append((freed, None))
                continue
            slots[:], per_day = trial_slots, trial_per_day
            queue.pop(0)
            if current_work is None and unplaced == 0 and blocks == [current.block]:
                staying.append(current)  # it landed back on its own place: not a change
            else:
                record(current, current_work, blocks, unplaced)
            cursor = blocks[-1].end if blocks else cursor
    return result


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
