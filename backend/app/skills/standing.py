"""
standing.py — "Am I on track?" in plain words: compares the share of the work done with the share of
the time gone, names the standing (on track / ahead / slightly behind / at risk / done) and, when
behind, one concrete fix in sessions per week.

Called by: services/insights_service.py (the "pace" answer for chat and the Progress "Ask" box)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_standing.py

Rules (points = percentage points of the whole goal):
  * work done >= 100%                         -> done
  * behind by <= ON_TRACK_POINTS (or ahead)    -> on track (ahead when more than AHEAD_POINTS ahead)
  * behind by <= SLIGHTLY_BEHIND_POINTS        -> slightly behind
  * more                                       -> at risk
The fix spreads the missing minutes over the weeks left, in the goal's usual session length:
"add 2 extra 2-hour sessions a week until 8 Jan". The words and every number are code's, so the
model only repeats them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

ON_TRACK_POINTS = 5
AHEAD_POINTS = 10
SLIGHTLY_BEHIND_POINTS = 15
DEFAULT_SESSION_MINUTES = 60


@dataclass(frozen=True)
class Standing:
    label: str  # done | on track | ahead | slightly behind | at risk
    percent_done: int
    percent_time: int
    points_behind: int  # negative = ahead
    fix: str  # one concrete step, empty when none is needed

    def sentence(self, title: str) -> str:
        if self.label == "done":
            return f"{title}: done. All the planned work is finished."
        gap = abs(self.points_behind)
        where = (
            f"{gap} points behind" if self.points_behind > 0 else f"{gap} points ahead" if gap else "level"
        )
        text = (
            f"{title}: {self.label}. {self.percent_done}% of the work is done and "
            f"{self.percent_time}% of the time has gone ({where})."
        )
        return f"{text} {self.fix}" if self.fix else text


def standing(
    total_minutes: int,
    done_minutes: int,
    start: date,
    deadline: date,
    today: date,
    session_minutes: int = DEFAULT_SESSION_MINUTES,
) -> Standing:
    percent_done = _percent(done_minutes, total_minutes)
    span = max(1, (deadline - start).days)
    percent_time = min(100, max(0, round(100 * (today - start).days / span)))
    behind = percent_time - percent_done
    if total_minutes > 0 and done_minutes >= total_minutes:
        return Standing("done", 100, percent_time, 0, "")
    if behind <= ON_TRACK_POINTS:
        label = "ahead" if behind < -AHEAD_POINTS else "on track"
        return Standing(label, percent_done, percent_time, behind, "Keep going as planned.")
    label = "slightly behind" if behind <= SLIGHTLY_BEHIND_POINTS else "at risk"
    return Standing(
        label,
        percent_done,
        percent_time,
        behind,
        _fix(behind, total_minutes, deadline, today, session_minutes, label),
    )


def _fix(behind: int, total: int, deadline: date, today: date, session_minutes: int, label: str) -> str:
    missing = math.ceil(total * behind / 100)
    days_left = (deadline - today).days
    if days_left <= 0:
        return "The deadline has passed: choose a new date or drop the optional steps."
    length = max(15, session_minutes)
    weeks_left = max(1.0, days_left / 7)
    per_week = math.ceil(missing / length / weeks_left)
    hours = f"{length // 60}-hour" if length % 60 == 0 else f"{length}-minute"
    plural = "s" if per_week != 1 else ""
    fix = f"To catch up, add {per_week} extra {hours} session{plural} a week until {_day(deadline)}."
    if label == "at risk":
        fix += " If that's too much, move the deadline or drop the optional steps."
    return fix


def _percent(part: int, whole: int) -> int:
    return min(100, round(100 * part / whole)) if whole > 0 else 0


def _day(value: date) -> str:
    return f"{value.day} {value:%b}"
