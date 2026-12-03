"""
time_block.py — The shared "piece of time" type used by every scheduling skill.

Called by: skills/slot_finder.py, skills/scheduler.py, skills/conflict_checker.py,
           services/calendar_service.py (to turn database rows into TimeBlocks)
Calls:     nothing (pure Python, no database, no model)
Tested in: tests/unit/skills/test_time_block.py

Why it exists: every skill talks about "a start and an end". Keeping that in one small,
immutable class means overlap and length are calculated the same way everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True, order=True)
class TimeBlock:
    """A half-open interval of time: [start, end). Touching blocks do not overlap."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ValueError(f"TimeBlock end ({self.end}) must be after start ({self.start})")

    @property
    def minutes(self) -> int:
        """Length of the block in whole minutes."""
        return int((self.end - self.start).total_seconds() // 60)

    def overlaps(self, other: TimeBlock) -> bool:
        """True when the two blocks share at least one moment (touching edges do not count)."""
        return self.start < other.end and other.start < self.end

    def contains(self, other: TimeBlock) -> bool:
        """True when `other` fits completely inside this block."""
        return self.start <= other.start and other.end <= self.end

    def shifted(self, minutes: int) -> TimeBlock:
        """A copy moved forward (or backward, if negative) by `minutes`."""
        delta = timedelta(minutes=minutes)
        return TimeBlock(self.start + delta, self.end + delta)


def merge_blocks(blocks: list[TimeBlock]) -> list[TimeBlock]:
    """Sort blocks and join any that overlap or touch, so busy time is a clean list."""
    merged: list[TimeBlock] = []
    for block in sorted(blocks):
        if merged and block.start <= merged[-1].end:
            last = merged[-1]
            merged[-1] = TimeBlock(last.start, max(last.end, block.end))
        else:
            merged.append(block)
    return merged
