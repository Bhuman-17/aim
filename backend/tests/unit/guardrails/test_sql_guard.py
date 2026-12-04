"""guardrails/sql_guard.py: what may be registered, what may run, and how it runs (no database)."""

import uuid
from datetime import UTC, datetime

import pytest

from app.guardrails import sql_guard
from app.guardrails.sql_guard import GuardedQuery, Param, SqlGuardError
from app.repositories.insights_repository import QUERIES

NOW = datetime(2026, 12, 4, tzinfo=UTC)
PERIOD = {"start": Param("datetime"), "end": Param("datetime")}


def q(sql, params=None, **kw):
    return GuardedQuery(name="t", description="", sql=sql, params=PERIOD if params is None else params, **kw)


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM work_sessions WHERE starts_at >= :start AND starts_at < :end",
        "SELECT 1 WHERE :start < :end; DROP TABLE goals",
        "SELECT 1 WHERE :start < :end -- comment",
        "SELECT 1 WHERE :start < :end /* hi */",
        "SELECT * FROM pg_catalog.pg_user WHERE :start < :end",
        "SELECT * FROM information_schema.tables WHERE :start < :end",
        "SELECT set_config('app.user_id', 'x', true) WHERE :start < :end",
        "SELECT pg_sleep(10) WHERE :start < :end",
        "WITH x AS (UPDATE goals SET title = 'a' RETURNING 1) SELECT * FROM x WHERE :start < :end",
        "SELECT * INTO copy_goals FROM goals WHERE :start < :end",
        "EXPLAIN SELECT 1 WHERE :start < :end",
    ],
)
def test_dangerous_sql_cannot_even_be_registered(sql):
    with pytest.raises(SqlGuardError):
        sql_guard.check_query(q(sql))


def test_parameters_must_match_the_sql_exactly():
    with pytest.raises(SqlGuardError, match="parameters"):
        sql_guard.check_query(q("SELECT 1 WHERE now() > :start"))  # :end declared but unused
    with pytest.raises(SqlGuardError, match="parameters"):
        sql_guard.check_query(q("SELECT 1 WHERE :start < :end AND :other IS NULL"))
    sql_guard.check_query(q("SELECT now()::date WHERE :start < :end"))  # a cast is not a parameter


def test_limits_are_bounded():
    with pytest.raises(SqlGuardError):
        sql_guard.check_query(q("SELECT 1 WHERE :start < :end", max_rows=10_000))
    with pytest.raises(SqlGuardError):
        sql_guard.check_query(q("SELECT 1 WHERE :start < :end", timeout_ms=60_000))
    with pytest.raises(SqlGuardError, match="duplicate"):
        sql_guard.registry(q("SELECT 1 WHERE :start < :end"), q("SELECT 2 WHERE :start < :end"))


def test_every_insights_query_passes_the_guard_and_counts_only_my_sessions():
    assert len(QUERIES) >= 5
    for query in QUERIES.values():
        sql_guard.check_query(query)
        if "work_sessions" in query.sql:
            assert "app_current_user_id()" in query.sql


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"start": NOW}, "expected parameters"),
        ({"start": NOW, "end": NOW, "extra": 1}, "expected parameters"),
        ({"start": "2026-12-01", "end": NOW}, "datetime"),
        ({"start": datetime(2026, 12, 1), "end": NOW}, "datetime"),  # naive
    ],
)
def test_parameters_are_typed(params, message):
    with pytest.raises(SqlGuardError, match=message):
        sql_guard.validate_params(q("SELECT 1 WHERE :start < :end"), params)


def test_other_parameter_kinds():
    spec = q(
        "SELECT 1 WHERE :g IS NOT NULL AND :n > 0 AND :c IS NOT NULL AND :z IS NOT NULL",
        {
            "g": Param("uuid"),
            "n": Param("int", 1, 10),
            "c": Param("choice", choices=("a", "b")),
            "z": Param("timezone"),
        },
    )
    good = {"g": uuid.uuid4(), "n": 5, "c": "a", "z": "Asia/Kolkata"}
    assert sql_guard.validate_params(spec, good) == good
    for bad in ({"g": "x"}, {"n": 11}, {"n": True}, {"c": "zz"}, {"z": "Mars/Base"}, {"z": "UTC'; --"}):
        with pytest.raises(SqlGuardError):
            sql_guard.validate_params(spec, {**good, **bad})


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def fetchmany(self, n):
        return [type("Row", (), {"_mapping": r})() for r in self.rows[:n]]


class FakeDb:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def execute(self, statement, params=None):
        self.calls.append((str(statement), params))
        return FakeResult(self.rows)


def test_run_sets_a_timeout_binds_parameters_and_limits_rows():
    allowed = sql_guard.registry(
        GuardedQuery("t", "", "SELECT n FROM x WHERE :start < :end", PERIOD, max_rows=2, timeout_ms=1500)
    )
    db = FakeDb([{"n": 1}, {"n": 2}, {"n": 3}])
    out = sql_guard.run(db, allowed, "t", {"start": NOW, "end": NOW})  # type: ignore[arg-type]
    assert db.calls[0][0] == "SET LOCAL statement_timeout = 1500"
    assert db.calls[1] == (
        "SELECT n FROM x WHERE :start < :end",
        {"start": NOW, "end": NOW},
    )  # bound, not pasted
    assert out.rows == [{"n": 1}, {"n": 2}] and out.truncated is True


def test_unknown_queries_never_run():
    db = FakeDb([])
    with pytest.raises(SqlGuardError, match="unknown query"):
        sql_guard.run(db, QUERIES, "SELECT * FROM users", {})  # type: ignore[arg-type]
    assert db.calls == []
