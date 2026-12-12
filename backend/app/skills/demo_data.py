"""
demo_data.py — The demo account's sample goals (GATE, a first 5K, a Dubai trip), laid out around today.

Called by: services/demo_service.py (scripts/seed_demo.py and the nightly reset)
Calls:     skills/effort_estimator.py (every step's minutes; nothing here invents a number),
           skills/trip_extras.py (a trip's consecutive days), skills/life_areas.py (each goal's area)
Tested in: tests/unit/skills/test_demo_data.py

Pure: give it today's date and time zone, get back plain rows. The same day always gives the same demo.
Sessions before today are shown as done (one as missed, so the replan story has something to show);
sessions from today on are planned. Every step has a real public source.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.skills.effort_estimator import SkillLevel, StepSize, estimate_step_minutes
from app.skills.life_areas import area_for
from app.skills.trip_extras import day_number, trip_day_dates

SESSION_CAP_MINUTES = 90  # one sitting is at most an hour and a half


@dataclass(frozen=True)
class DemoStep:
    title: str
    description: str
    size: StepSize
    source_title: str
    source_url: str


@dataclass(frozen=True)
class DemoGoal:
    title: str
    domain: str
    goal_type: str
    plan_shape: str
    priority: str
    deadline_days: int
    hour: int  # when this goal's sessions start each day
    first_day: int  # day offset (from today) of the first session; negative = already under way
    every_days: int  # one session every N days
    steps: tuple[DemoStep, ...]
    trip_start: int | None = None  # day offset of "Day 1"; "Day N" steps are whole days from there on

    @property
    def area(self) -> str:
        return area_for(self.domain, (), self.title)


GATE = DemoGoal(
    title="Crack GATE CSE 2027",
    domain="competitive exam",
    goal_type="study",
    plan_shape="effort",
    priority="high",
    deadline_days=75,
    hour=7,
    first_day=-6,
    every_days=2,
    steps=(
        DemoStep(
            "Engineering maths: linear algebra",
            "Matrices, rank, eigenvalues; 30 previous-year questions.",
            StepSize.MEDIUM,
            "GATE CSE syllabus (IIT)",
            "https://gate2026.iitg.ac.in/",
        ),
        DemoStep(
            "Discrete maths: graphs and counting",
            "Graph theory, combinatorics, recurrences.",
            StepSize.MEDIUM,
            "NPTEL Discrete Mathematics",
            "https://nptel.ac.in/courses/106106183",
        ),
        DemoStep(
            "Data structures and algorithms",
            "Trees, heaps, hashing, sorting; time complexity.",
            StepSize.LARGE,
            "NPTEL Programming, Data Structures and Algorithms",
            "https://nptel.ac.in/courses/106106127",
        ),
        DemoStep(
            "Operating systems",
            "Scheduling, deadlocks, memory management, paging.",
            StepSize.LARGE,
            "NPTEL Operating Systems",
            "https://nptel.ac.in/courses/106105214",
        ),
        DemoStep(
            "Databases",
            "ER model, normal forms, SQL, transactions.",
            StepSize.MEDIUM,
            "NPTEL Database Management Systems",
            "https://nptel.ac.in/courses/106105175",
        ),
        DemoStep(
            "Full mock test and review",
            "One timed 3-hour mock, then review every wrong answer.",
            StepSize.MEDIUM,
            "GATE official mock test",
            "https://gate2026.iitg.ac.in/",
        ),
    ),
)

FIVE_K = DemoGoal(
    title="Run my first 5K",
    domain="fitness",
    goal_type="personal",
    plan_shape="routine",
    priority="medium",
    deadline_days=42,
    hour=18,
    first_day=-5,
    every_days=2,
    steps=(
        DemoStep(
            "Week 1: walk-run intervals",
            "1 minute running, 90 seconds walking, 8 rounds.",
            StepSize.SMALL,
            "NHS Couch to 5K",
            "https://www.nhs.uk/live-well/exercise/running-and-aerobic-exercises/get-running-with-couch-to-5k/",
        ),
        DemoStep(
            "Week 2: longer running blocks",
            "90 seconds running, 2 minutes walking, 6 rounds.",
            StepSize.SMALL,
            "NHS Couch to 5K",
            "https://www.nhs.uk/live-well/exercise/running-and-aerobic-exercises/get-running-with-couch-to-5k/",
        ),
        DemoStep(
            "Week 3: rest and stretch",
            "A lighter week: easy walks and stretching.",
            StepSize.SMALL,
            "NHS: how to stretch after exercise",
            "https://www.nhs.uk/live-well/exercise/how-to-warm-up-before-exercising/",
        ),
        DemoStep(
            "Week 4: 5 minutes non-stop",
            "Two 5-minute runs with a walk between.",
            StepSize.SMALL,
            "NHS Couch to 5K",
            "https://www.nhs.uk/live-well/exercise/running-and-aerobic-exercises/get-running-with-couch-to-5k/",
        ),
        DemoStep(
            "Week 5: 20 minutes running",
            "One steady 20-minute run at a talking pace.",
            StepSize.SMALL,
            "NHS Couch to 5K",
            "https://www.nhs.uk/live-well/exercise/running-and-aerobic-exercises/get-running-with-couch-to-5k/",
        ),
        DemoStep(
            "Race day: 5K",
            "Warm up, run the 5K at an easy pace, cool down.",
            StepSize.SMALL,
            "parkrun: what to expect",
            "https://www.parkrun.com/about/",
        ),
    ),
)

DUBAI = DemoGoal(
    title="Dubai trip with family",
    domain="travel",
    goal_type="trip",
    plan_shape="itinerary",
    priority="medium",
    deadline_days=12,  # the trip's last day (trip_start + 2)
    hour=20,
    first_day=-2,
    every_days=4,
    trip_start=10,
    steps=(
        DemoStep(
            "Check visa rules for Indian passports",
            "Visa on arrival or e-visa; documents for each person.",
            StepSize.SMALL,
            "UAE government: visas",
            "https://u.ae/en/information-and-services/visa-and-emirates-id",
        ),
        DemoStep(
            "Book flights and hotel",
            "Compare dates; keep within the trip budget.",
            StepSize.SMALL,
            "Visit Dubai: plan your trip",
            "https://www.visitdubai.com/en/plan-your-trip",
        ),
        DemoStep(
            "Pack and check documents",
            "Passports, visas, tickets, travel insurance, adapters.",
            StepSize.SMALL,
            "UAE government: travelling to the UAE",
            "https://u.ae/en/information-and-services/visiting-and-exploring-the-uae",
        ),
        DemoStep(
            "Day 1: Old Dubai and the souks",
            "Al Fahidi, abra ride across the Creek, Gold and Spice Souks.",
            StepSize.SMALL,
            "Visit Dubai: Old Dubai",
            "https://www.visitdubai.com/en/places-to-visit/al-fahidi-historical-neighbourhood",
        ),
        DemoStep(
            "Day 2: Burj Khalifa and Dubai Mall",
            "Book 'At the Top' tickets for sunset; the fountain show.",
            StepSize.SMALL,
            "Burj Khalifa: tickets",
            "https://www.burjkhalifa.ae/en/",
        ),
        DemoStep(
            "Day 3: Al Marmoom Desert Conservation Reserve, sunset safari",
            "Afternoon pickup; pack water, sunscreen, closed shoes.",
            StepSize.SMALL,
            "Visit Dubai: desert experiences",
            "https://www.visitdubai.com/en/things-to-do/desert-activities",
        ),
    ),
)

GOALS = (GATE, FIVE_K, DUBAI)

EVENTS = (  # (title, day offset, start hour, hours): the demo person's own busy time
    ("Office stand-up", 1, 10, 1),
    ("Dentist", 3, 17, 1),
    ("Cousin's birthday dinner", 5, 19, 3),
)

FACTS = (  # (key, value, category): what AIm "remembers" about the demo person
    ("wake_time", "Usually up by 6:30", "schedule"),
    ("study_place", "Studies best in the morning at home", "preference"),
    ("home_city", "Pune", "home"),
    ("running_shoes", "Has running shoes, no watch", "other"),
)


@dataclass(frozen=True)
class DemoSession:
    goal_index: int
    step_index: int
    starts_at: datetime
    ends_at: datetime
    status: str
    actual_minutes: int | None


def step_minutes(step: DemoStep) -> int:
    return estimate_step_minutes(step.size, SkillLevel.INTERMEDIATE)


def trip_days(today: date) -> list[tuple[int, int, date]]:
    """(goal index, step index, date) of every "Day N" step of a trip: consecutive days from Day 1, like a
    plan the app books itself (skills/trip_extras.trip_day_dates)."""
    out = []
    for g, goal in enumerate(GOALS):
        if goal.trip_start is not None:
            start = today + timedelta(days=goal.trip_start)
            days = trip_day_dates([(s, step.title) for s, step in enumerate(goal.steps)], start)
            out += [(g, s, day) for s, day in sorted(days.items())]
    return out


def sessions(today: date, tz: ZoneInfo) -> list[DemoSession]:
    """One session per step, every `every_days` days from `first_day`; the past is done (one missed).
    The days of a trip have none: they are whole days on the calendar (trip_days)."""
    out: list[DemoSession] = []
    for g, goal in enumerate(GOALS):
        for s, step in enumerate(goal.steps):
            if goal.trip_start is not None and day_number(step.title) is not None:
                continue
            day = today + timedelta(days=goal.first_day + s * goal.every_days)
            start = datetime.combine(day, time(goal.hour), tzinfo=tz)
            minutes = min(step_minutes(step), SESSION_CAP_MINUTES)
            past = day < today
            missed = past and g == 0 and s == 1  # the GATE plan has one missed session to replan
            status = "missed" if missed else "done" if past else "planned"
            out.append(
                DemoSession(
                    g,
                    s,
                    start,
                    start + timedelta(minutes=minutes),
                    status,
                    minutes if status == "done" else None,
                )
            )
    return out


def deadline(goal: DemoGoal, today: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(today + timedelta(days=goal.deadline_days), time(23, 0), tzinfo=tz)
