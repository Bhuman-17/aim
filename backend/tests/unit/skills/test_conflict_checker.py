"""Tests for skills/conflict_checker.py."""

from datetime import datetime

from app.skills.conflict_checker import PlannedSession, find_conflicts
from app.skills.time_block import TimeBlock

SAT = datetime(2026, 12, 12)


def block(h1: int, m1: int, h2: int, m2: int = 0) -> TimeBlock:
    return TimeBlock(SAT.replace(hour=h1, minute=m1), SAT.replace(hour=h2, minute=m2))


SESSIONS = [
    PlannedSession("p1", "embeddings", block(16, 0, 17)),
    PlannedSession("p2", "embeddings", block(18, 0, 19)),
    PlannedSession("p3", "vector-db", block(19, 10, 20, 10)),
    PlannedSession("p4", "pinned", block(17, 30, 18), is_flexible=False),
]


def test_only_clashing_sessions_are_returned():
    friend = block(17, 0, 20)  # meeting a friend 5 to 8 pm
    conflicts = find_conflicts(friend, SESSIONS, now=SAT.replace(hour=9))
    assert {c.session.session_id for c in conflicts} == {"p2", "p3", "p4"}


def test_pinned_sessions_are_kept_and_short_events_shorten():
    conflicts = {c.session.session_id: c for c in find_conflicts(block(17, 30, 17, 45), SESSIONS, now=SAT)}
    assert conflicts["p4"].action == "keep"
    short = find_conflicts(block(18, 0, 18, 15), SESSIONS, now=SAT)
    assert short[0].action == "shorten"


def test_interrupted_session_counts_work_done():
    busy_now = block(18, 25, 19, 30)
    conflicts = find_conflicts(busy_now, SESSIONS, now=SAT.replace(hour=18, minute=25))
    by_id = {c.session.session_id: c for c in conflicts}
    assert by_id["p2"].minutes_done == 25
    assert by_id["p3"].minutes_done == 0
