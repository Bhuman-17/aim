"""
sql_guard.py — The only way the Insights agent's questions reach the database: allow-listed, read-only,
parameterised queries with a row limit and a time limit.

Called by: repositories/insights_repository.py (which defines the allow-listed queries)
Calls:     SQLAlchemy (text + bound parameters)
Tested in: tests/unit/guardrails/test_sql_guard.py, tests/integration/test_insights.py

Rules, checked in this order:
  1. When a query is REGISTERED (import time): it must be one SELECT/WITH statement, no ';', no
     comments, no write/admin keywords, no system catalogs, and its :parameters must match its spec
     exactly. A bad query stops the app from starting instead of being found later.
  2. When it RUNS: the name must be on the allow-list; parameters must be exactly the declared ones,
     each the declared type (aware datetime / uuid / int within bounds / one of the choices / a
     real IANA time zone). Values are
     bound by the driver, never pasted into the SQL text.
  3. The database enforces `SET LOCAL statement_timeout` and the guard fetches at most max_rows + 1
     rows (so it can say "truncated"), inside the caller's transaction, which runs as `pilot_app`
     with row-level security: a query can only ever see the asking user's rows.
The model never writes SQL: it only picks a query name and a period label.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from typing import Any
from zoneinfo import available_timezones

from sqlalchemy import text
from sqlalchemy.orm import Session

DEFAULT_TIMEOUT_MS = 2000
DEFAULT_MAX_ROWS = 50
HARD_MAX_ROWS = 200

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|truncate|grant|revoke|copy|vacuum|analyze|"
    r"execute|call|do|set|reset|lock|listen|notify|prepare|comment|security|into|pg_sleep|"
    r"dblink|lo_import|lo_export|current_setting|set_config)\b|pg_catalog|information_schema|--|/\*|;",
    re.IGNORECASE,
)
PARAM = re.compile(r"(?<!:):([a-z_][a-z0-9_]*)")


class SqlGuardError(ValueError):
    """A query or its parameters broke a rule; nothing was run."""


@dataclass(frozen=True)
class Param:
    kind: str  # "datetime" | "uuid" | "int" | "choice" | "timezone"
    minimum: int | None = None
    maximum: int | None = None
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class GuardedQuery:
    name: str
    description: str  # what it answers (shown to the model to choose from)
    sql: str
    params: Mapping[str, Param] = field(default_factory=dict)
    max_rows: int = DEFAULT_MAX_ROWS
    timeout_ms: int = DEFAULT_TIMEOUT_MS


@dataclass(frozen=True)
class GuardedResult:
    rows: list[dict[str, Any]]
    truncated: bool


def check_query(query: GuardedQuery) -> GuardedQuery:
    """Registration-time checks (rule 1). Returns the query so a registry can be built with it."""
    sql = query.sql.strip()
    if not re.match(r"^(select|with)\b", sql, re.IGNORECASE):
        raise SqlGuardError(f"{query.name}: only SELECT / WITH queries are allowed")
    bad = FORBIDDEN.search(sql)
    if bad:
        raise SqlGuardError(f"{query.name}: forbidden SQL ({bad.group(0)!r})")
    used = set(PARAM.findall(sql))
    if used != set(query.params):
        raise SqlGuardError(f"{query.name}: parameters {sorted(used)} don't match {sorted(query.params)}")
    if not 1 <= query.max_rows <= HARD_MAX_ROWS:
        raise SqlGuardError(f"{query.name}: max_rows must be 1..{HARD_MAX_ROWS}")
    if not 100 <= query.timeout_ms <= 10_000:
        raise SqlGuardError(f"{query.name}: timeout must be 100..10000 ms")
    return query


def registry(*queries: GuardedQuery) -> dict[str, GuardedQuery]:
    names = [q.name for q in queries]
    if len(set(names)) != len(names):
        raise SqlGuardError("duplicate query names")
    return {q.name: check_query(q) for q in queries}


def validate_params(query: GuardedQuery, params: Mapping[str, Any]) -> dict[str, Any]:
    """Rule 2: exactly the declared parameters, each of the declared type and range."""
    if set(params) != set(query.params):
        raise SqlGuardError(f"{query.name}: expected parameters {sorted(query.params)}")
    clean: dict[str, Any] = {}
    for name, spec in query.params.items():
        value = params[name]
        if spec.kind == "datetime":
            if not isinstance(value, datetime) or value.tzinfo is None:
                raise SqlGuardError(f"{name} must be a time-zone-aware datetime")
        elif spec.kind == "uuid":
            if not isinstance(value, uuid.UUID):
                raise SqlGuardError(f"{name} must be a UUID")
        elif spec.kind == "int":
            if isinstance(value, bool) or not isinstance(value, int):
                raise SqlGuardError(f"{name} must be a whole number")
            if (spec.minimum is not None and value < spec.minimum) or (
                spec.maximum is not None and value > spec.maximum
            ):
                raise SqlGuardError(f"{name} is out of range")
        elif spec.kind == "timezone":
            if not isinstance(value, str) or value not in _zones():
                raise SqlGuardError(f"{name} must be an IANA time zone")
        elif spec.kind == "choice":
            if value not in spec.choices:
                raise SqlGuardError(f"{name} must be one of {spec.choices}")
        else:
            raise SqlGuardError(f"{name}: unknown parameter kind {spec.kind}")
        clean[name] = value
    return clean


def run(
    db: Session, allowed: Mapping[str, GuardedQuery], name: str, params: Mapping[str, Any]
) -> GuardedResult:
    """Rules 2 and 3: run an allow-listed query with bound parameters, a timeout and a row limit."""
    query = allowed.get(name)
    if query is None:
        raise SqlGuardError(f"unknown query {name!r}")
    values = validate_params(query, params)
    # SET LOCAL lasts until the end of the caller's transaction; the value is an int we control.
    db.execute(text(f"SET LOCAL statement_timeout = {int(query.timeout_ms)}"))
    result = db.execute(text(query.sql), values)
    rows = [dict(row._mapping) for row in result.fetchmany(query.max_rows + 1)]
    return GuardedResult(rows=rows[: query.max_rows], truncated=len(rows) > query.max_rows)


@cache
def _zones() -> frozenset[str]:
    return frozenset(available_timezones())
