"""
plan_service.py — Turns a draft plan into a timetable preview, and books it once approved.

Called by: services/chat_service.py (preview when the graph pauses for approval; booking on approve)
Calls:     services/calendar_service.py (free time), integrations/images.py (plan picture),
           skills/plan_inputs.py, skills/scheduler.py,
           skills/backward_scheduler.py, skills/routine_planner.py, skills/priority_score.py,
           repositories/goal_repository.py, repositories/step_repository.py
Tested in: tests/unit/services/test_plan_service.py (compute_schedule, no database)

Every number on the preview card (minutes, dates, fits / doesn't fit) comes from the skills,
using the user's own answers and their real free time:
  effort    -> scheduler.schedule_steps            (all work before the deadline day)
  countdown -> backward_scheduler.plan_countdown   (each task before its latest-by date)
  routine   -> routine_planner.progression + place_routine
Approval recomputes the schedule against the calendar as it is NOW (it may have changed since the
preview), then writes the goal, its answers, steps and work sessions in the user's transaction.
"""

from __future__ import annotations

import logging
import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.exc import SQLAlchemyError

from app.core.disclaimers import CARE_NOTES, PLAN_PREVIEW_LINE
from app.core.user_context import UserContext
from app.integrations.images import get_image_finder
from app.models.event import Event, EventKind, EventSource
from app.models.goal import Goal, GoalAnswer, GoalStatus
from app.models.step import Step
from app.models.work_session import WorkSession
from app.repositories import (
    event_repository,
    goal_repository,
    photo_cache_repository,
    step_repository,
    user_repository,
    work_session_repository,
)
from app.schemas.chat_schemas import (
    BudgetOut,
    FeasibilityOut,
    ImageOut,
    LinkOut,
    PlanPreviewOut,
    PreviewSession,
    PreviewStep,
    TripDayOut,
)
from app.services import calendar_service
from app.skills import care_rules, life_areas
from app.skills.backward_scheduler import CountdownTask, LeadTime, plan_countdown
from app.skills.feasibility import LABELS, Feasibility, assess
from app.skills.photo_query import MAX_DAY_PHOTOS, day_photo_query
from app.skills.plan_inputs import PlanInputs, Shape, parse_plan_inputs, scheduling_shape
from app.skills.priority_score import Importance, Priority, calculate_priority_score
from app.skills.routine_planner import place_routine, progression
from app.skills.scheduler import FocusLevel, StepToSchedule, rules_for_focus, schedule_steps, usable_minutes
from app.skills.time_block import TimeBlock
from app.skills.time_preference import TimeWindow, apply_window
from app.skills.trip_extras import MAX_TRIP_DAYS, trip_day_dates

logger = logging.getLogger(__name__)
PHOTO_CACHE_AGE = timedelta(days=30)

MIN_SLOT_MINUTES = 15


@dataclass
class ScheduleOutcome:
    sessions: list[tuple[int, TimeBlock]] = field(default_factory=list)  # (step position, block)
    needed_minutes: int = 0
    available_minutes: int = 0
    leftover_minutes: int = 0
    latest_by: dict[int, datetime] = field(default_factory=dict)
    ends_on: datetime | None = None
    trip_days: dict[int, date] = field(default_factory=dict)  # "Day N" steps -> their real date
    due: datetime | None = None  # the goal's due date when it isn't ends_on: a trip's last day

    def __post_init__(self) -> None:
        # One number for "you have X free" and "does it fit?": when work is left over although the calendar
        # has more free time (the daily limits), the time that can really be booked is what was booked.
        if self.leftover_minutes > 0:
            self.available_minutes = min(self.available_minutes, self.needed_minutes - self.leftover_minutes)

    @property
    def fits(self) -> bool:
        return self.leftover_minutes == 0


def plan_window(inputs: PlanInputs, now: datetime, tz: ZoneInfo) -> datetime:
    """When the plan must be finished: the START of the deadline / fixed day, or the routine's end."""
    if inputs.shape == Shape.ROUTINE:
        assert inputs.weeks is not None
        return now + timedelta(days=7 * inputs.weeks)
    day = inputs.deadline if inputs.shape == Shape.EFFORT else inputs.fixed_date
    assert day is not None
    if day <= now.astimezone(tz).date():  # "by tonight": until midnight, not the start of today
        day = now.astimezone(tz).date() + timedelta(days=1)
    return datetime.combine(day, time(0, 0), tz)


def compute_schedule(
    draft: dict[str, Any],
    inputs: PlanInputs,
    free_slots: list[TimeBlock],
    focus: FocusLevel,
    max_sessions_per_day: int,
    now: datetime,
    tz: ZoneInfo,
    trip_end: date | None = None,
) -> ScheduleOutcome:
    """Pure: the timetable for a draft plan in the given free time (no database, no model)."""
    steps = draft["steps"]
    ends_on = plan_window(inputs, now, tz)
    trip: dict[int, date] = {}
    if _is_trip(draft) and inputs.fixed_date:
        if trip_end and trip_end < inputs.fixed_date:
            trip_end = None  # an end before the start is no end
        # the trip's days go on their real dates (skills/trip_extras.py); only prep work is scheduled
        trip = trip_day_dates([(s["position"], s["title"]) for s in steps], inputs.fixed_date, trip_end)
        steps = [s for s in steps if s["position"] not in trip]
    if draft.get("waits_for_clearance"):
        return _clearance_only(steps, free_slots, focus, max_sessions_per_day, now, ends_on)
    routine_start = now
    # a week of rest after an injury (skills/care_rules.py) or "from tomorrow" (skills/time_preference.py)
    first_day = max((d for d in (draft.get("start_after"), draft.get("start_on")) if d), default=None)
    if first_day:
        start = datetime.combine(date.fromisoformat(first_day), time(0, 0), tz)
        if inputs.shape == Shape.ROUTINE and start > now:
            # The routine's weeks count from the end of the rest, so week 1 isn't lost (E14 bug 4).
            routine_start = start
            ends_on = start + (ends_on - now)
        free_slots = [TimeBlock(max(b.start, start), b.end) for b in free_slots if b.end > start]
        free_slots = [b for b in free_slots if b.minutes >= MIN_SLOT_MINUTES]
    window = TimeWindow.from_dict(draft.get("time_window"))
    if window:  # "6 am", "mornings": only free time inside that window, if there is any
        free_slots = apply_window(free_slots, window, MIN_SLOT_MINUTES) or free_slots
    rules = rules_for_focus(focus, max_sessions_per_day)
    if draft.get("session_minutes"):  # "1 hour a day": one session a day of that length
        length = int(draft["session_minutes"])
        rules = replace(
            rules, session_minutes=length, min_session_minutes=min(30, length), max_sessions_per_day=1
        )
    if draft.get("daily_minutes"):  # "only 2 hours a day", "3 h on weekdays, 6 on weekends"
        caps = {int(day): int(minutes) for day, minutes in draft["daily_minutes"].items()}
        # enough sessions to use a long day's budget ("6 hours on weekends"), at most 6
        most = min(6, max(rules.max_sessions_per_day, math.ceil(max(caps.values()) / rules.session_minutes)))
        rules = replace(rules, daily_minutes=caps, max_sessions_per_day=most)
    if draft.get("weekly_minutes"):  # "about 15 hours a week"
        rules = replace(rules, weekly_minutes=int(draft["weekly_minutes"]))
    available = usable_minutes(free_slots, rules)

    if inputs.shape == Shape.ROUTINE:
        assert inputs.weeks is not None and inputs.sessions_per_week is not None
        routine = place_routine(
            progression(inputs.level, inputs.weeks, inputs.sessions_per_week, draft.get("session_minutes")),
            free_slots,
            routine_start,
        )
        placed = [
            (steps[phase]["position"], p.block)
            for p, phase in zip(
                routine.placed,
                routine_phases([p.session.week for p in routine.placed], len(steps), inputs.weeks),
                strict=True,
            )
        ]
        return ScheduleOutcome(
            sessions=placed,
            needed_minutes=routine.needed_minutes,
            available_minutes=available,
            leftover_minutes=routine.leftover_minutes,
            ends_on=ends_on,
        )

    if inputs.shape == Shape.COUNTDOWN:
        tasks = [
            CountdownTask(str(s["position"]), s["title"], s["est_minutes"], LeadTime(s["lead_time"]))
            for s in steps
        ]
        result = plan_countdown(tasks, free_slots, rules, now, ends_on)
        schedule = result.schedule
        latest = {int(k): v for k, v in result.latest_by.items()}
        if trip:
            return ScheduleOutcome(
                sessions=[(int(s.step_id), s.block) for s in schedule.sessions],
                needed_minutes=schedule.needed_minutes,
                available_minutes=schedule.available_minutes,
                leftover_minutes=schedule.leftover_minutes,
                latest_by=latest,
                ends_on=ends_on,
                trip_days=trip,
                due=datetime.combine(_last_day(trip, inputs.fixed_date, trip_end), TRIP_DAY[1], tz),
            )
    else:
        schedule = schedule_steps(
            [StepToSchedule(str(s["position"]), s["title"], s["est_minutes"]) for s in steps],
            free_slots,
            rules,
            ends_on,
        )
        latest = {}
    return ScheduleOutcome(
        sessions=[(int(s.step_id), s.block) for s in schedule.sessions],
        needed_minutes=schedule.needed_minutes,
        available_minutes=schedule.available_minutes,
        leftover_minutes=schedule.leftover_minutes,
        latest_by=latest,
        ends_on=ends_on,
    )


def _is_trip(draft: dict[str, Any]) -> bool:
    """A day-by-day trip, also when the model called it a countdown to departure."""
    return draft.get("plan_shape") == "itinerary" or (
        draft.get("plan_shape") == "countdown" and draft.get("area") == "travel"
    )


def _last_day(trip: dict[int, date], first: date | None, stated_end: date | None) -> date:
    """The trip's last day: the end date the user gave, or the last day card when that is later."""
    last = max(trip.values())
    if stated_end and first and first <= stated_end < first + timedelta(days=MAX_TRIP_DAYS):
        return max(last, stated_end)
    return last


def routine_phases(weeks_of_sessions: list[int], phases: int, weeks: int) -> list[int]:
    """Which step (0-based) each routine session belongs to: steps follow each other week by week, or
    session by session when there are more steps than weeks (so no step is left without a session)."""
    if phases <= weeks:
        return [min(phases - 1, (week - 1) * phases // weeks) for week in weeks_of_sessions]
    count = len(weeks_of_sessions)
    return [index * phases // count for index in range(count)]


def step_minutes(draft: dict[str, Any], outcome: ScheduleOutcome) -> dict[int, int]:
    """{step position: minutes}. One source of truth for a plan's hours: in a routine the sessions ARE
    the work, so a step lasts as long as its booked sessions (production, 12 Dec 2026: the plan page said
    12 h while 5 h 45 min were booked). Other plans keep the step's own estimate."""
    minutes = {s["position"]: s["est_minutes"] for s in draft["steps"]}
    if draft["plan_shape"] != Shape.ROUTINE.value or draft.get("waits_for_clearance"):
        return minutes
    booked: dict[int, int] = {}
    for position, block in outcome.sessions:
        booked[position] = booked.get(position, 0) + block.minutes
    return minutes | booked


TRIP_DAY = (time(0, 0), time(23, 59))  # a trip day blocks the whole day, like "busy all day"
CLEARANCE_WINDOW_DAYS = 14  # the check-up is booked within two weeks (or before the plan's end)


def _clearance_only(
    steps: list[dict[str, Any]],
    free_slots: list[TimeBlock],
    focus: FocusLevel,
    max_sessions_per_day: int,
    now: datetime,
    ends_on: datetime,
) -> ScheduleOutcome:
    """After an injury, before clearance: ONLY the doctor/physio check-up is placed, never training
    (skills/care_rules.py CLEARANCE_STEP). The other steps wait for "I'm cleared"."""
    checkup = [s for s in steps if s.get("fixed") == "clearance"]
    until = min(ends_on, now + timedelta(days=CLEARANCE_WINDOW_DAYS))
    schedule = schedule_steps(
        [StepToSchedule(str(s["position"]), s["title"], s["est_minutes"]) for s in checkup],
        [b for b in free_slots if b.start < until],
        rules_for_focus(focus, max_sessions_per_day),
        until,
    )
    return ScheduleOutcome(
        sessions=[(int(s.step_id), s.block) for s in schedule.sessions],
        needed_minutes=schedule.needed_minutes,
        available_minutes=schedule.available_minutes,
        leftover_minutes=schedule.leftover_minutes,
        ends_on=ends_on,
    )


def options_when_short(draft: dict[str, Any], outcome: ScheduleOutcome) -> list[str]:
    if outcome.fits:
        return []
    options = ["more_time", "later_date"]
    if any(s.get("optional") for s in draft["steps"]):
        options.append("drop_optional")
    return options


def _inputs(ctx: UserContext, draft: dict[str, Any], answers: dict[str, str]) -> PlanInputs:
    return parse_plan_inputs(scheduling_shape(Shape(draft["plan_shape"])), answers, ctx.now().date())


def _outcome(
    ctx: UserContext, draft: dict[str, Any], inputs: PlanInputs, answers: dict[str, str]
) -> ScheduleOutcome:
    now = ctx.now()
    end = plan_window(inputs, now, ctx.tz)
    if inputs.shape == Shape.ROUTINE and draft.get("start_after"):  # a rest week moves the end too
        rest = datetime.combine(date.fromisoformat(draft["start_after"]), time(0, 0), ctx.tz)
        end += max(timedelta(0), rest - now)
    window = TimeWindow.from_dict(draft.get("time_window"))
    opens_at = window.start if window and window.exact else None  # "gym at 6 am", though the day starts at 7
    slots = calendar_service.free_blocks(ctx, now, end, MIN_SLOT_MINUTES, opens_at=opens_at)
    preferences = user_repository.get_preferences(ctx.db, ctx.user_id)
    focus = FocusLevel(preferences.focus_level) if preferences else FocusLevel.MEDIUM
    per_day = preferences.max_sessions_per_day if preferences else 2
    trip_end = _iso_date(answers.get("end_date"))
    return compute_schedule(draft, inputs, slots, focus, per_day, now, ctx.tz, trip_end)


def _iso_date(raw: str | None) -> date | None:
    try:
        return date.fromisoformat((raw or "")[:10])
    except ValueError:
        return None


def build_preview(
    ctx: UserContext,
    draft: dict[str, Any],
    answers: dict[str, str],
    care_area: str | None,
    flags: list[str],
) -> PlanPreviewOut:
    inputs = _inputs(ctx, draft, answers)
    outcome = _outcome(ctx, draft, inputs, answers)
    titles = {s["position"]: s["title"] for s in draft["steps"]}
    assert outcome.ends_on is not None
    feasibility = _feasibility(ctx, draft, outcome)
    day_photos = _day_photos(ctx, draft)
    minutes = step_minutes(draft, outcome)
    return PlanPreviewOut(
        title=draft["title"],
        domain=draft["domain"],
        plan_shape=draft["plan_shape"],
        summary=draft["summary"],
        steps=[
            PreviewStep(
                position=s["position"],
                title=s["title"],
                description=s["description"],
                est_minutes=minutes[s["position"]],
                optional=s["optional"],
                source_ref=s["source_ref"],
                latest_by=outcome.latest_by.get(s["position"]),
                image=day_photos.get(s["position"]),
            )
            for s in draft["steps"]
        ],
        sessions=[
            PreviewSession(step_position=pos, title=titles[pos], starts_at=block.start, ends_at=block.end)
            for pos, block in outcome.sessions
        ],
        trip_days=[
            TripDayOut(step_position=pos, title=titles[pos], day=day)
            for pos, day in sorted(outcome.trip_days.items())
        ],
        fits=outcome.fits,
        needed_minutes=outcome.needed_minutes,
        available_minutes=outcome.available_minutes,
        leftover_minutes=outcome.leftover_minutes,
        options=options_when_short(draft, outcome),
        ends_on=outcome.due or outcome.ends_on,
        care_area=care_area,
        care_note=CARE_NOTES.get(care_area or ""),
        notes=list(draft.get("notes") or []),
        disclaimer=PLAN_PREVIEW_LINE,
        flags=flags,
        feasibility=FeasibilityOut(
            label=feasibility.label,
            reasons=feasibility.reasons,
            fix=feasibility.fix,
            wellbeing=feasibility.wellbeing,
        ),
        links=[LinkOut(**link) for link in draft.get("links", [])],
        budget=BudgetOut(**draft["budget"]) if draft.get("budget") else None,
        image=ImageOut(**_image(ctx, draft)),
    )


class _DbPhotos:
    """The shared Unsplash cache (migration 0018) as integrations/images.PhotoStore; 30 days fresh."""

    def __init__(self, ctx: UserContext) -> None:
        self._ctx = ctx

    def get(self, key: str) -> tuple[bool, dict[str, Any] | None]:
        row = photo_cache_repository.get(self._ctx.db, key)
        if row is None or self._ctx.now() - row.fetched_at > PHOTO_CACHE_AGE:
            return False, None
        return True, row.photo

    def put(self, key: str, photo: dict[str, Any] | None) -> None:
        try:
            with self._ctx.db.begin_nested():  # a failed write never spoils the plan's transaction
                photo_cache_repository.put(self._ctx.db, key, photo)
        except SQLAlchemyError as error:
            logger.warning("Photo cache write failed (%s)", type(error).__name__)


def _photos(ctx: UserContext) -> _DbPhotos | None:
    return _DbPhotos(ctx) if ctx.db is not None else None


def _image(ctx: UserContext, draft: dict[str, Any]) -> dict[str, Any]:
    query = draft.get("image_query") or draft["title"]
    return get_image_finder().for_plan(query, draft.get("playbook"), _photos(ctx)).as_dict()


def _day_photos(ctx: UserContext, draft: dict[str, Any]) -> dict[int, ImageOut]:
    """Photos for an itinerary's day cards ("Day 2: Old Dubai"), at most MAX_DAY_PHOTOS, none if absent."""
    if draft.get("plan_shape") != "itinerary" and draft.get("playbook") != "travel":
        return {}
    place = str(draft.get("image_query") or draft["title"])
    finder, store = get_image_finder(), _photos(ctx)
    out: dict[int, ImageOut] = {}
    for step in draft["steps"]:
        if len(out) >= MAX_DAY_PHOTOS:
            break
        query = day_photo_query(place, step["title"])
        photo = finder.photo(query, store) if query else None
        if photo is not None:
            out[step["position"]] = ImageOut.model_validate(photo, from_attributes=True)
    return out


WHOLE_DAY_MINUTES = 23 * 60
WELLBEING_DAYS = 14  # the wellbeing check looks at the next two weeks


def _feasibility(ctx: UserContext, draft: dict[str, Any], outcome: ScheduleOutcome) -> Feasibility:
    """Time (code) + the Critic's scope label + the wellbeing check, worst wins (skills/feasibility.py)."""
    assert outcome.ends_on is not None
    now = ctx.now()
    end = min(outcome.ends_on, now + timedelta(days=WELLBEING_DAYS))
    busy: dict[Any, int] = {}
    blocks = calendar_service.busy_blocks(ctx, now, end) if end > now else []
    blocks += [block for _, block in outcome.sessions if block.start < end]
    for block in blocks:
        if block.minutes >= WHOLE_DAY_MINUTES:
            continue  # a trip day or "busy all day" is an event, not hours of work
        day = block.start.astimezone(ctx.tz).date()
        busy[day] = busy.get(day, 0) + block.minutes
    hint = draft.get("feasibility_hint") or {}
    money = draft.get("budget_hint") or {}  # a budget short of the trip's minimum (skills/trip_budget.py)
    if LABELS.index(money.get("label") or "realistic") > LABELS.index(hint.get("label") or "realistic"):
        hint = money
    return assess(
        outcome.needed_minutes,
        outcome.available_minutes,
        outcome.leftover_minutes,
        now,
        outcome.ends_on,
        scope_label=hint.get("label"),
        scope_reason=hint.get("reason"),
        scope_fix=hint.get("fix"),
        busy_minutes_by_day=busy,
        clashes=draft.get("clashes") or [],
    )


def booked_summary(ctx: UserContext, goal_id: uuid.UUID) -> dict[str, Any]:
    """What an approved plan booked, from the database, for the chat's "Done!" reply: the plan's
    title, how many sessions and minutes, the first and last session (the user's clock), and for a plan
    of fixed work (`effort`) the minutes that found no place before the deadline."""
    goal = goal_repository.get_goal(ctx.db, goal_id)
    rows = work_session_repository.list_goal_sessions(ctx.db, ctx.user_id, goal_id, ctx.now())
    out: dict[str, Any] = {"title": goal.title if goal else "", "sessions": len(rows)}
    if rows:
        first, first_title = rows[0]
        out |= {
            "minutes": sum(int((s.ends_at - s.starts_at).total_seconds() // 60) for s, _ in rows),
            "first_at": first.starts_at.astimezone(ctx.tz).isoformat(),
            "first_title": first_title,
            "last_at": rows[-1][0].starts_at.astimezone(ctx.tz).isoformat(),
        }
    if goal and rows and goal.plan_shape == Shape.EFFORT.value:
        out["unplaced_minutes"] = _unplaced_minutes(
            step_repository.list_steps(ctx.db, goal_id), [s for s, _ in rows]
        )
    return out


def _unplaced_minutes(steps: Sequence[Step], sessions: Sequence[WorkSession]) -> int:
    """Work in the plan that has no session. 0 when the plan waits for a check-up: there only the
    check-up is booked on purpose, so nothing "did not fit"."""
    if any(step.title == care_rules.CLEARANCE_STEP["title"] for step in steps):
        return 0
    booked: dict[uuid.UUID, int] = {}
    for s in sessions:
        booked[s.step_id] = booked.get(s.step_id, 0) + int((s.ends_at - s.starts_at).total_seconds() // 60)
    return sum(max(0, step.est_minutes - booked.get(step.id, 0)) for step in steps)


def approve_plan(
    ctx: UserContext,
    draft: dict[str, Any],
    answers: dict[str, str],
    questions_asked: list[dict[str, Any]],
) -> uuid.UUID:
    """Book the approved plan: goal + answers + steps + work sessions, in one transaction."""
    inputs = _inputs(ctx, draft, answers)
    outcome = _outcome(ctx, draft, inputs, answers)
    assert outcome.ends_on is not None
    space = user_repository.get_personal_space(ctx.db, ctx.user_id)
    if space is None:
        raise RuntimeError("Personal space missing")
    goal = goal_repository.add_goal(
        ctx.db,
        Goal(
            space_id=space.id,
            created_by=ctx.user_id,
            goal_type=None,
            domain=draft["domain"][:80],
            plan_shape=scheduling_shape(Shape(draft["plan_shape"])).value,
            title=draft["title"][:300],
            deadline=outcome.due or outcome.ends_on,
            priority=Priority.MEDIUM,
            importance=Importance.NORMAL,
            priority_score=calculate_priority_score(
                outcome.ends_on.date(), Priority.MEDIUM, Importance.NORMAL, ctx.now().date()
            ),
            status=GoalStatus.PLANNED,
            links=[LinkOut(**link).model_dump() for link in draft.get("links", [])],
            budget=BudgetOut(**draft["budget"]).model_dump() if draft.get("budget") else None,
            area=draft.get("area") or life_areas.area_for(draft["domain"], (), draft["title"]),
        ),
    )
    labels = {
        q["id"]: (q["text"], {o["value"]: o["label"] for o in q.get("options", [])}) for q in questions_asked
    }
    step_repository.add_answers(
        ctx.db,
        [
            GoalAnswer(goal_id=goal.id, question=labels[qid][0], answer=labels[qid][1].get(value, value))
            for qid, value in answers.items()
            if qid in labels
        ],
    )
    minutes = step_minutes(draft, outcome)
    steps = step_repository.add_steps(
        ctx.db,
        [
            Step(
                goal_id=goal.id,
                position=s["position"],
                title=s["title"][:300],
                description=s["description"],
                size=s["size"],
                est_minutes=minutes[s["position"]],
                prereq_step_ids=[],
                source_ref=s["source_ref"],
            )
            for s in draft["steps"]
        ],
    )
    by_position = {step.position: step for step in steps}
    for s in draft["steps"]:
        by_position[s["position"]].prereq_step_ids = [
            by_position[p].id for p in s["prereq_positions"] if p in by_position
        ]
    step_repository.add_sessions(
        ctx.db,
        [
            WorkSession(
                step_id=by_position[pos].id, user_id=ctx.user_id, starts_at=block.start, ends_at=block.end
            )
            for pos, block in outcome.sessions
        ],
    )
    _add_trip_days(ctx, space.id, draft, outcome)
    return goal.id


def _add_trip_days(
    ctx: UserContext, space_id: uuid.UUID, draft: dict[str, Any], outcome: ScheduleOutcome
) -> None:
    """Each day of the trip as an all-day entry on its real date, so nothing else is booked over it."""
    titles = {s["position"]: s["title"] for s in draft["steps"]}
    for pos, day in sorted(outcome.trip_days.items()):
        event_repository.add_event(
            ctx.db,
            Event(
                space_id=space_id,
                owner_id=ctx.user_id,
                title=titles[pos][:300],
                starts_at=datetime.combine(day, TRIP_DAY[0], ctx.tz),
                ends_at=datetime.combine(day, TRIP_DAY[1], ctx.tz),
                kind=EventKind.FIXED,
                source=EventSource.CHAT,
            ),
        )
