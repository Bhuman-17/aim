"""
weekly_target.py — The words and numbers of a "file fact + my progress" reply: the weekly target a cited
file fact states ("Run 4 times per week"), this week's progress line and the comparison of the two.

Called by: agents/file_progress_agent.py
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_weekly_target.py

Every number comes from its input: the target from the (already checked) file text, planned and done
from the database (insights_repository "sessions_by_area"). The model writes none of them, and it
never judges whether the user is on track: compare() does, with fixed rules.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# "4 runs a week", "Run 4 times per week", "3 sessions each week", "5 workouts weekly"
TARGET = re.compile(
    r"\b(\d{1,2})\s+(runs?|times|sessions?|workouts?|days|classes|lessons|walks|rides|swims)"
    r"\s+(?:a|per|each|every|in a)\s+week\b|\b(\d{1,2})\s+(runs?|sessions?|workouts?)\s+weekly\b",
    re.I,
)
MAX_TARGET = 21  # three a day, every day: anything above is not a weekly session target


@dataclass(frozen=True)
class WeeklyTarget:
    count: int
    unit: str  # as the file says it: "times", "runs", "sessions"...


def weekly_target(text: str) -> WeeklyTarget | None:
    """The first weekly count the text states; None when it states none."""
    for match in TARGET.finditer(text):
        number, unit = (
            (match.group(1), match.group(2)) if match.group(1) else (match.group(3), match.group(4))
        )
        count = int(number)
        if 1 <= count <= MAX_TARGET:
            unit = unit.lower()
            if count == 1 and unit.endswith("s") and unit != "times":
                unit = unit[:-1]
            return WeeklyTarget(count, unit)
    return None


def percent(part: int, whole: int) -> int:
    """Whole percent, rounded half up (5 of 8 -> 63)."""
    return int(100 * part / whole + 0.5) if whole else 0


def progress_line(area_name: str, planned: int, done: int) -> str:
    """ "This week: 5 of 8 fitness sessions done (63%)." or the plain "none planned" line."""
    what = f"{area_name} sessions" if area_name else "sessions"
    if planned <= 0:
        return f"You have no {what} planned this week yet."
    return f"This week: {done} of {planned} {what} done ({percent(done, planned)}%)."


def compare(target: WeeklyTarget | None, planned: int, done: int) -> str:
    """One short comparison with the file's weekly target, by fixed rules ("" with no target)."""
    if target is None:
        return ""
    goal = f"{target.count} {target.unit} a week"
    if done >= target.count:
        return f"That meets your guide's {goal}."
    if planned >= target.count:
        left = target.count - done
        return f"Your guide says {goal}, so {left} more to go this week."
    if planned <= 0:
        return f"Your guide says {goal}: none are booked yet."
    verb = "is" if planned == 1 else "are"
    return f"Your guide says {goal}, but only {planned} {verb} booked this week."
