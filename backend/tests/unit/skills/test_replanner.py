"""Tests for skills/replanner.py — one test per rule promised in the module header, plus property tests."""

import random
from datetime import datetime, timedelta
from itertools import combinations

from app.skills.replanner import MAX_CASCADE, GoalSession, rebook_missed, replan_for_event
from app.skills.time_block import TimeBlock, merge_blocks

MONDAY = datetime(2026, 12, 7)
FAR = MONDAY + timedelta(days=30)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return MONDAY + timedelta(days=day, hours=hour, minutes=minute)


def block(day: int, hour: int, minutes: int, minute: int = 0) -> TimeBlock:
    start = at(day, hour, minute)
    return TimeBlock(start, start + timedelta(minutes=minutes))


def session(sid: str, order: int, b: TimeBlock, goal: str = "g", flexible: bool = True) -> GoalSession:
    return GoalSession(sid, f"step{order}", goal, order, b, flexible)


def evenings(days: range) -> list[TimeBlock]:
    return [TimeBlock(at(d, 18), at(d, 22)) for d in days]


def test_rule_1_only_clashing_sessions_change():
    a = session("a", 1, block(0, 18, 60))
    b = session("b", 2, block(1, 18, 60))
    free = [TimeBlock(at(0, 19), at(0, 22)), TimeBlock(at(1, 19, 10), at(1, 22))]
    result = replan_for_event(block(0, 18, 60), [a, b], free, {"g": FAR}, at(0, 9))
    assert [c.session_id for c in result.changes] == ["a"]
    assert result.fits


def test_rule_2_and_3_moved_session_keeps_order_and_avoids_busy_time():
    a = session("a", 1, block(0, 18, 60))
    b = session("b", 2, block(2, 18, 60))
    # free time: Monday after the event, Tuesday, and Wednesday after b
    free = [
        TimeBlock(at(0, 19), at(0, 22)),
        TimeBlock(at(1, 18), at(1, 22)),
        TimeBlock(at(2, 19, 10), at(2, 22)),
    ]
    result = replan_for_event(block(0, 18, 60), [a, b], free, {"g": FAR}, at(0, 9))
    change = result.changes[0]
    assert change.action == "move"
    assert all(nb.end <= b.block.start for nb in change.new_blocks)  # still before step 2
    assert all(any(f.contains(nb) for f in free) for nb in change.new_blocks)


def test_rule_3_later_step_is_not_moved_before_an_earlier_step():
    a = session("a", 1, block(1, 18, 60))
    b = session("b", 2, block(1, 20, 60))
    free = [TimeBlock(at(0, 18), at(0, 22)), TimeBlock(at(1, 21, 10), at(1, 23))]
    result = replan_for_event(block(1, 20, 60), [a, b], free, {"g": FAR}, at(0, 9))
    (change,) = result.changes
    assert all(nb.start >= a.block.end for nb in change.new_blocks)


def test_rule_3b_later_sessions_cascade_when_order_leaves_no_room():
    # Step 1 at 06:30, step 2 right after it at 07:40; an event takes 06:30-07:30.
    a = session("a", 1, block(0, 6, 60, minute=30))
    b = session("b", 2, block(0, 7, 60, minute=40))
    other_goal = session("x", 1, block(0, 9, 60), goal="other")
    free = [
        TimeBlock(at(0, 7, 30), at(0, 7, 40)),
        TimeBlock(at(0, 8, 50), at(0, 9)),
        TimeBlock(at(0, 10), at(0, 22)),
    ]
    result = replan_for_event(
        block(0, 6, 60, minute=30), [a, b, other_goal], free, {"g": FAR, "other": FAR}, at(0, 0)
    )
    assert result.fits
    by_id = {c.session_id: c for c in result.changes}
    assert set(by_id) == {"a", "b"}  # the other goal is untouched
    assert by_id["a"].new_blocks[-1].end <= by_id["b"].new_blocks[0].start  # order kept
    assert all(not nb.overlaps(other_goal.block) for c in result.changes for nb in c.new_blocks)


def test_rule_3b_cascade_stops_at_a_pinned_session():
    a = session("a", 1, block(0, 18, 60))
    pinned = session("p", 2, block(0, 19, 60), flexible=False)
    free = [TimeBlock(at(0, 20), at(0, 22))]
    result = replan_for_event(block(0, 18, 60), [a, pinned], free, {"g": FAR}, at(0, 9))
    assert [c.session_id for c in result.changes] == ["a"]  # the pinned step 2 never moves
    (change,) = result.changes
    # Rule 3c: no room before the pinned step, so the work goes after it - and the change says so.
    assert change.new_blocks == (block(0, 20, 60),)
    assert change.order_relaxed
    assert result.fits


def test_rule_3c_packed_calendar_moves_a_few_sessions_not_the_whole_plan():
    """Regression (WebKit check, 4 Dec): mornings 06:30-09:40 packed with sessions in step order every day;
    a 30-min "Busy now" over the first session used to shift all 60 sessions one place along."""
    sessions, order = [], 1
    for day in range(10):
        start = at(day, 6, 30)
        for n in range(3):
            sessions.append(session(f"d{day}s{n}", order, TimeBlock(start, start + timedelta(minutes=60))))
            start += timedelta(minutes=70)
            order += 1
    free = [TimeBlock(at(d, 9, 40), at(d, 22)) for d in range(10)]
    event = TimeBlock(at(0, 6, 38), at(0, 7, 8))
    # Every day is exactly at the cap of 3 sessions.
    result = replan_for_event(event, sessions, free, {"g": at(12, 0)}, at(0, 6, 38), max_sessions_per_day=3)

    assert result.fits
    assert len(result.changes) <= 1 + 3  # the clashing session + at most MAX_CASCADE others
    moved_first = next(c for c in result.changes if c.session_id == "d0s0")
    assert moved_first.minutes_done == 8  # rule 6: the 8 minutes before the event are kept
    assert sum(b.minutes for b in moved_first.new_blocks) == 52
    # Rule 9: the done piece + its rest are one session, so the rest may stay on the same (full) day.
    assert all(b.start.date() == at(0, 0).date() for b in moved_first.new_blocks)


def test_rule_4_deadline_and_leftover_reported():
    a = session("a", 1, block(0, 18, 60))
    result = replan_for_event(
        block(0, 18, 60), [a], [TimeBlock(at(0, 19), at(0, 19, 30))], {"g": at(1, 0)}, at(0, 9)
    )
    (change,) = result.changes
    assert sum(nb.minutes for nb in change.new_blocks) == 30
    assert change.unplaced_minutes == 30
    assert not result.fits


def test_rule_5_short_event_shortens_the_session():
    a = session("a", 1, block(0, 18, 60))
    event = block(0, 18, 15)  # 18:00-18:15
    result = replan_for_event(event, [a], evenings(range(1, 3)), {"g": FAR}, at(0, 9))
    (change,) = result.changes
    assert change.action == "shorten"
    assert change.kept == TimeBlock(at(0, 18, 15), at(0, 19))
    assert sum(nb.minutes for nb in change.new_blocks) == 15


def test_rule_6_done_minutes_are_kept_and_not_rebooked():
    a = session("a", 1, block(0, 18, 60))
    now = at(0, 18, 25)
    event = TimeBlock(now, now + timedelta(minutes=45))
    result = replan_for_event(event, [a], evenings(range(1, 3)), {"g": FAR}, now)
    (change,) = result.changes
    assert change.minutes_done == 25
    assert change.kept == TimeBlock(at(0, 18), at(0, 18, 25))
    assert sum(nb.minutes for nb in change.new_blocks) == 35


def test_rule_7_pinned_session_is_kept():
    a = session("a", 1, block(0, 18, 60), flexible=False)
    result = replan_for_event(block(0, 18, 60), [a], evenings(range(1, 3)), {"g": FAR}, at(0, 9))
    (change,) = result.changes
    assert change.action == "keep" and change.new_blocks == ()
    assert result.moved_count == 0


def test_rule_9_daily_cap_counts_staying_sessions():
    a = session("a", 1, block(0, 18, 60))
    stay1 = session("s1", 0, block(1, 18, 30))  # an earlier step, so `a` must come after it anyway
    stay2 = session("s2", 0, block(1, 19, 30))
    free = [TimeBlock(at(1, 20), at(1, 22)), TimeBlock(at(2, 18), at(2, 22))]
    result = replan_for_event(
        block(0, 18, 60), [a, stay1, stay2], free, {"g": FAR}, at(0, 9), max_sessions_per_day=2
    )
    # Tuesday already has two sessions of this goal, so the moved work goes to Wednesday
    assert all(nb.start.date() != at(1, 0).date() for nb in result.changes[0].new_blocks)


def test_missed_work_is_rebooked_after_now():
    a = session("a", 1, block(0, 18, 60))
    result = rebook_missed([(a, 40)], [a], evenings(range(0, 3)), {"g": FAR}, at(0, 20))
    (change,) = result.changes
    assert change.action == "rebook"
    assert sum(nb.minutes for nb in change.new_blocks) == 40
    assert all(nb.start >= at(0, 20) for nb in change.new_blocks)


def test_property_random_calendars():
    """Rules 2, 3, 4 and 8 on 300 random calendars."""
    rng = random.Random(7)
    for _ in range(300):
        now = at(0, 8)
        sessions: list[GoalSession] = []
        cursor = at(0, 8)
        order = {"g1": 1, "g2": 1}
        for n in range(rng.randint(2, 10)):  # sessions laid out along time, never overlapping
            goal = rng.choice(["g1", "g2"])
            order[goal] += rng.choice([0, 1])
            b = TimeBlock(cursor, cursor + timedelta(minutes=rng.choice([30, 45, 60])))
            sessions.append(session(f"s{n}", order[goal], b, goal, flexible=rng.random() > 0.1))
            cursor = b.end + timedelta(minutes=rng.choice([0, 30, 120, 600]))
        busy = [s.block for s in sessions]
        event_start = at(rng.randint(0, 3), rng.choice([8, 9, 18, 19]), rng.choice([0, 15, 30]))
        event = TimeBlock(event_start, event_start + timedelta(minutes=rng.choice([10, 30, 90, 180])))
        free = _free_between([TimeBlock(at(d, 7), at(d, 23)) for d in range(0, 10)], busy + [event], now)
        deadlines = {"g1": at(rng.randint(6, 10), 0), "g2": at(rng.randint(6, 10), 0)}

        result = replan_for_event(event, sessions, free, deadlines, now, max_sessions_per_day=3)

        changed = {c.session_id for c in result.changes}
        staying = [s for s in sessions if s.session_id not in changed]
        new_blocks = [nb for c in result.changes for nb in c.new_blocks]
        # usable time: the free slots plus the old places of the sessions that moved (cascade)
        usable = merge_blocks(free + [c.before for c in result.changes])
        for c in result.changes:
            original = c.before.minutes
            kept = c.kept.minutes if c.kept else 0
            assert original == kept + sum(nb.minutes for nb in c.new_blocks) + c.unplaced_minutes  # rule 8
            s = next(x for x in sessions if x.session_id == c.session_id)
            for nb in c.new_blocks:
                assert nb.start >= now and nb.end <= deadlines[s.goal_id]  # rule 4
                assert not nb.overlaps(event)
                assert any(f.contains(nb) for f in usable)  # rule 2
                for other in staying:
                    assert not nb.overlaps(other.block)
                    if other.goal_id == s.goal_id and other.order < s.order:
                        assert nb.start >= other.block.end  # rule 3 (holds even when relaxed)
                    if other.goal_id == s.goal_id and other.order > s.order and nb.end > other.block.start:
                        assert c.order_relaxed  # rule 3, or 3c: flagged so the user is told
        for x, y in combinations(new_blocks, 2):
            assert not x.overlaps(y)
        by_id = {x.session_id: x for x in sessions}
        for c1, c2 in combinations(result.changes, 2):  # rule 3b: moved sessions keep step order too
            s1, s2 = by_id[c1.session_id], by_id[c2.session_id]
            if s1.goal_id != s2.goal_id or s1.order == s2.order or not (c1.new_blocks and c2.new_blocks):
                continue
            first, second = (c1, c2) if s1.order < s2.order else (c2, c1)
            if not (first.order_relaxed or second.order_relaxed):
                assert first.new_blocks[-1].end <= second.new_blocks[0].start
        clashing = sum(1 for s in sessions if s.block.overlaps(event))
        assert len(result.changes) <= clashing * (1 + MAX_CASCADE)  # rule 1: the cascade is bounded
        for c in result.changes:
            if c.action == "move" and c.new_blocks:
                assert by_id[c.session_id].is_flexible  # rule 7


def _free_between(windows: list[TimeBlock], busy: list[TimeBlock], now: datetime) -> list[TimeBlock]:
    free: list[TimeBlock] = []
    for w in windows:
        cursor = max(w.start, now)
        for b in sorted(b for b in busy if b.overlaps(w)):
            if b.start > cursor:
                free.append(TimeBlock(cursor, b.start))
            cursor = max(cursor, b.end)
        if cursor < w.end:
            free.append(TimeBlock(cursor, w.end))
    return free


def test_every_occurrence_of_a_repeating_event_is_handled_once():
    a = session("a", 1, block(0, 18, 60))
    b = session("b", 2, block(1, 18, 60))
    occurrences = [block(d, 18, 60, minute=30) for d in range(3)]  # 18:30-19:30 daily
    free = [TimeBlock(at(d, 20), at(d, 22)) for d in range(3)]
    result = replan_for_event(occurrences, [a, b], free, {"g": FAR}, at(0, 9))
    assert sorted(c.session_id for c in result.changes) == ["a", "b"]
    assert result.fits
    for c in result.changes:
        assert all(not nb.overlaps(o) for nb in c.new_blocks for o in occurrences)
