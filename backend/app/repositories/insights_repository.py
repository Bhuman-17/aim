"""
insights_repository.py — The allow-list: every question the Insights agent may ask the database.

Called by: services/insights_service.py
Calls:     guardrails/sql_guard.py (checks each query at import, then runs it with bound parameters,
           a time limit and a row limit)
Tested in: tests/unit/guardrails/test_sql_guard.py (every query passes the guard),
           tests/integration/test_insights.py (they run on Postgres and see only the user's rows)

Each query is read-only, takes the period as :start / :end (computed by skills/periods.py) and
counts only the asking user's own work sessions (`app_current_user_id()`); row-level security
limits goals and steps to the user's spaces on top of that. Minutes done: a done session counts
its actual minutes (or its booked length), a partial one its actual minutes - as in skills/progress.py.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.guardrails import sql_guard
from app.guardrails.sql_guard import GuardedQuery, GuardedResult, Param

DONE_MINUTES = """CASE ws.status
    WHEN 'done' THEN COALESCE(
        ws.actual_minutes, round(extract(epoch FROM ws.ends_at - ws.starts_at) / 60)::int)
    WHEN 'partial' THEN COALESCE(ws.actual_minutes, 0)
    ELSE 0 END"""
BOOKED_MINUTES = "round(extract(epoch FROM ws.ends_at - ws.starts_at) / 60)::int"
PERIOD = {"start": Param("datetime"), "end": Param("datetime")}
MINE = "ws.user_id = app_current_user_id() AND ws.starts_at >= :start AND ws.starts_at < :end"

QUERIES = sql_guard.registry(
    GuardedQuery(
        name="time_done",
        description=(
            "How much time I worked in the period, over all goals (minutes and sessions), and my "
            "completion rate (share of booked sessions done)."
        ),
        sql=f"""SELECT COALESCE(sum({DONE_MINUTES}), 0)::int AS minutes_done,
                count(*) FILTER (WHERE ws.status IN ('done', 'partial'))::int AS sessions_done,
                COALESCE(sum({BOOKED_MINUTES}), 0)::int AS minutes_booked,
                count(*)::int AS sessions_booked
            FROM work_sessions ws WHERE {MINE}""",
        params=PERIOD,
        max_rows=1,
    ),
    GuardedQuery(
        name="time_by_goal",
        description="Per goal: minutes booked vs minutes done in the period.",
        sql=f"""SELECT g.title AS goal, COALESCE(sum({BOOKED_MINUTES}), 0)::int AS minutes_booked,
                COALESCE(sum({DONE_MINUTES}), 0)::int AS minutes_done
            FROM work_sessions ws JOIN steps st ON st.id = ws.step_id JOIN goals g ON g.id = st.goal_id
            WHERE {MINE}
            GROUP BY g.title ORDER BY minutes_done DESC, g.title""",
        params=PERIOD,
        max_rows=20,
    ),
    GuardedQuery(
        name="sessions_by_area",
        description=(
            "Per life area (fitness, learning, travel...): how many sessions I had planned in the period "
            "and how many I did."
        ),
        # one row per goal: the service maps a goal without a stored area to one (skills/life_areas.py)
        sql="""SELECT g.title AS goal, g.area AS area, g.domain AS domain,
                count(*)::int AS sessions_planned,
                count(*) FILTER (WHERE ws.status IN ('done', 'partial'))::int AS sessions_done
            FROM work_sessions ws JOIN steps st ON st.id = ws.step_id JOIN goals g ON g.id = st.goal_id
            WHERE ws.user_id = app_current_user_id() AND ws.starts_at >= :start AND ws.starts_at < :end
            GROUP BY g.id, g.title, g.area, g.domain ORDER BY g.title""",
        params=PERIOD,
        max_rows=50,
    ),
    GuardedQuery(
        name="time_by_week",
        description="Planned vs done hours per week (one row per week, also weeks with nothing booked).",
        sql=f"""WITH weeks AS (
                SELECT generate_series(
                    date_trunc('week', CAST(:start AS timestamptz) AT TIME ZONE :zone),
                    date_trunc('week', (CAST(:end AS timestamptz) - interval '1 second') AT TIME ZONE :zone),
                    interval '1 week') AS week)
            SELECT to_char(w.week, 'FMDD Mon') AS week_of,
                COALESCE(sum({BOOKED_MINUTES}), 0)::int AS minutes_booked,
                COALESCE(sum({DONE_MINUTES}) FILTER (WHERE ws.id IS NOT NULL), 0)::int AS minutes_done
            FROM weeks w
            LEFT JOIN work_sessions ws
              ON ws.user_id = app_current_user_id() AND ws.starts_at >= :start AND ws.starts_at < :end
             AND date_trunc('week', ws.starts_at AT TIME ZONE :zone) = w.week
            GROUP BY w.week ORDER BY w.week""",
        params={**PERIOD, "zone": Param("timezone")},
        max_rows=10,
    ),
    GuardedQuery(
        name="time_by_weekday",
        description="Which days of the week I work most: minutes done per weekday in the period.",
        sql=f"""SELECT to_char(ws.starts_at AT TIME ZONE :zone, 'FMDay') AS weekday,
                extract(isodow FROM ws.starts_at AT TIME ZONE :zone)::int AS day_number,
                COALESCE(sum({DONE_MINUTES}), 0)::int AS minutes_done
            FROM work_sessions ws WHERE {MINE}
            GROUP BY weekday, day_number ORDER BY day_number""",
        params={**PERIOD, "zone": Param("timezone")},
        max_rows=7,
    ),
    GuardedQuery(
        name="missed_sessions",
        description="Sessions I missed or only partly did in the period, per goal.",
        sql="""SELECT g.title AS goal,
                count(*) FILTER (WHERE ws.status = 'missed')::int AS missed,
                count(*) FILTER (WHERE ws.status = 'partial')::int AS partly_done
            FROM work_sessions ws JOIN steps st ON st.id = ws.step_id JOIN goals g ON g.id = st.goal_id
            WHERE ws.user_id = app_current_user_id() AND ws.starts_at >= :start AND ws.starts_at < :end
              AND ws.status IN ('missed', 'partial')
            GROUP BY g.title ORDER BY missed DESC, g.title""",
        params=PERIOD,
        max_rows=20,
    ),
    GuardedQuery(
        name="steps_status",
        description=(
            "Per goal: how many steps are finished (done minutes reached the estimate) and how many "
            "are left. Ignores the period."
        ),
        sql=f"""WITH per_step AS (
                SELECT st.goal_id, st.est_minutes,
                       COALESCE(sum({DONE_MINUTES})
                                FILTER (WHERE ws.user_id = app_current_user_id()), 0) AS done
                FROM steps st LEFT JOIN work_sessions ws ON ws.step_id = st.id
                GROUP BY st.id, st.goal_id, st.est_minutes)
            SELECT g.title AS goal, count(*)::int AS steps,
                   count(*) FILTER (WHERE p.done >= p.est_minutes)::int AS steps_finished
            FROM per_step p JOIN goals g ON g.id = p.goal_id
            WHERE g.status IN ('planned', 'done')
            GROUP BY g.title ORDER BY g.title""",
        max_rows=20,
    ),
    GuardedQuery(
        name="upcoming_sessions",
        description="My booked sessions in the period (use with next_7_days for what's coming up), per goal.",
        sql=f"""SELECT g.title AS goal, count(*)::int AS sessions,
                COALESCE(sum({BOOKED_MINUTES}), 0)::int AS minutes,
                min(ws.starts_at) AS first_start
            FROM work_sessions ws JOIN steps st ON st.id = ws.step_id JOIN goals g ON g.id = st.goal_id
            WHERE {MINE} AND ws.status = 'planned'
            GROUP BY g.title ORDER BY first_start""",
        params=PERIOD,
        max_rows=20,
    ),
)


def describe() -> list[tuple[str, str]]:
    return [(q.name, q.description) for q in QUERIES.values()]


def run_query(db: Session, name: str, start: datetime, end: datetime, zone: str) -> GuardedResult:
    """Run one allow-listed query; it receives only the parameters it declares."""
    available: dict[str, Any] = {"start": start, "end": end, "zone": zone}
    query = QUERIES.get(name)
    params = {k: v for k, v in available.items() if query is not None and k in query.params}
    return sql_guard.run(db, QUERIES, name, params)
