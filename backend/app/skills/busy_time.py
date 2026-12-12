"""
busy_time.py — Checks a busy time the user told the chat about ("office offsite tomorrow 9 to 7") before
it goes into their calendar: a real date that isn't past, times as the user said them, end after start.

Called by: services/chat_service.py (ChatReplanner.add_busy)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_busy_time.py

The model only copies the user's own words into a date and HH:MM times (agents/busy_agent.py); this file
decides whether they make a valid block. "All day" with no times is the whole day (00:00 to 23:59).

Several at once ("meeting 10-11, gym 10:30-11:30, call mom at 25:00", golden G057): an impossible clock
time like 25:00 gets the real time it most likely means (01:00 the next day) offered back, and
`overlap_fixes` keeps the first of two overlapping blocks and offers the other the next free time of
the same length on that day, so two things are never booked at once without the user knowing.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta

_HHMM = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_PAST_MIDNIGHT = re.compile(r"^(2[4-9]|3\d|4[0-7]):([0-5]\d)$")  # "25:00": a clock past 23:59
_PAST_59 = re.compile(r"^([01]?\d|2[0-3]):([6-9]\d)$")  # "19:75" ("7:75 pm"): minutes past 59
ALL_DAY = (time(0, 0), time(23, 59))
POINT_MINUTES = 30  # a busy time with only a start ("call at 9 pm")


class BusyTimeError(ValueError):
    """A busy time that can't go into the calendar; the message is shown to the user."""


def parse_hhmm(value: str | None, day: date | None = None) -> time | None:
    if not value:
        return None
    match = _HHMM.match(value.strip())
    past = _PAST_MIDNIGHT.match(value.strip())
    if past:
        real = time(int(past.group(1)) - 24, int(past.group(2)))
        when = f" on {day + timedelta(days=1):%a %d %b}" if day else " the next day"
        raise BusyTimeError(
            f"{value.strip()} isn't a real time. Did you mean {real:%H:%M}{when}, or something before "
            "midnight, like 23:00? Tell me the time and I'll add it."
        )
    over = _PAST_59.match(value.strip())
    if over:
        hours, minutes = int(over.group(1)), int(over.group(2))
        total = hours * 60 + minutes
        meant = f"{total // 60 % 24:02d}:{total % 60:02d}"
        raise BusyTimeError(
            f"{value.strip()} isn't a real time. Did you mean {meant}? Tell me the time and I'll add it."
        )
    if not match:
        raise BusyTimeError(f"I couldn't read the time “{value}”. Try something like “9 am to 7 pm”.")
    return time(int(match.group(1)), int(match.group(2)))


def check(
    day_iso: str, start: str | None, end: str | None, all_day: bool, today: date
) -> tuple[date, time, time]:
    """(day, start, end) for the calendar, or BusyTimeError with a friendly reason."""
    try:
        day = date.fromisoformat(day_iso)
    except (TypeError, ValueError) as error:
        raise BusyTimeError("Which day is that? Try “tomorrow 9 am to 7 pm”.") from error
    if day < today:
        raise BusyTimeError("That day has already passed, so there's nothing to move.")
    begin, finish = parse_hhmm(start, day), parse_hhmm(end, day)
    if begin is None and finish is None:
        if not all_day:
            raise BusyTimeError("What time are you busy? Try “tomorrow 9 am to 7 pm”, or say “all day”.")
        return day, *ALL_DAY
    if begin is not None and finish is None and not all_day:  # "call mom at 9 pm": a short block
        later = datetime.combine(day, begin) + timedelta(minutes=POINT_MINUTES)
        finish = later.time() if later.date() == day else ALL_DAY[1]
    if begin is None or finish is None:
        raise BusyTimeError("When does it start and end? Try “9 am to 7 pm”.")
    if finish <= begin:
        raise BusyTimeError("The end time must be after the start time.")
    return day, begin, finish


@dataclass(frozen=True)
class Block:
    """A checked busy time on one day."""

    title: str
    day: date
    start: time
    end: time

    def minutes(self) -> int:
        return _minutes(self.end) - _minutes(self.start)


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _clashes(a: Block, b: Block) -> bool:
    return a.day == b.day and a.start < b.end and b.start < a.end


def overlap_fixes(
    blocks: list[Block], calendar: Sequence[Block] = ()
) -> tuple[list[Block], list[tuple[Block, Block, Block | None]]]:
    """(blocks to add, [(held back, the block it overlaps, the same block at the next free time that
    day or None)]). Blocks are taken in time order; the first of two overlapping ones stays.
    `calendar`: events already in the user's calendar; the offered time misses them too (R05)."""
    keep: list[Block] = []
    held: list[tuple[Block, Block]] = []
    for block in sorted(blocks, key=lambda b: (b.day, b.start, b.end)):
        hit = next((k for k in keep if _clashes(k, block)), None)
        if hit is None:
            keep.append(block)
        else:
            held.append((block, hit))
    taken = [*keep, *calendar]
    out = []
    for block, hit in held:
        fix = _next_free(block, taken)
        if fix is not None:
            taken.append(fix)  # two held-back blocks are never offered the same time
        out.append((block, hit, fix))
    return keep, out


def _next_free(block: Block, taken: list[Block]) -> Block | None:
    """The same length, starting at the end of a block already that day, clashing with none of them."""
    length = timedelta(minutes=block.minutes())
    ends = sorted(k.end for k in taken if k.day == block.day and k.end > block.start)
    for start in ends:
        finish = datetime.combine(block.day, start) + length
        if finish.date() != block.day:
            return None
        candidate = replace(block, start=start, end=finish.time())
        if not any(_clashes(candidate, k) for k in taken):
            return candidate
    return None
