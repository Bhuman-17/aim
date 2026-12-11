"""
eval_report_repository.py — Reads the newest evaluation SLO report from `eval_reports` (migration 0019).

Called by: services/admin_service.py (latest), evaluation/run_evals.py and scripts/publish_slo_report.py (add)
Calls:     the database (as pilot_app; row-level security lets only admins and reviewers read)
Tested in: tests/integration/test_eval_reports.py

The app never writes this table: evaluation/run_evals.py and scripts/publish_slo_report.py insert
with the owner role.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

LATEST_SQL = text("SELECT report FROM eval_reports ORDER BY finished_at DESC, id DESC LIMIT 1")
INSERT_SQL = text(
    "INSERT INTO eval_reports (run, finished_at, report) VALUES (:run, :finished, CAST(:report AS jsonb)) "
    "ON CONFLICT (run, finished_at) DO UPDATE SET report = EXCLUDED.report"
)


def latest(db: Session) -> dict[str, Any] | None:
    """The newest report this caller may read, or None (none yet, or not staff)."""
    row = db.execute(LATEST_SQL).first()
    return dict(row[0]) if row and isinstance(row[0], dict) else None


def add(db: Session, report: dict[str, Any]) -> None:
    """Store one report (owner role only: evaluation/run_evals.py, scripts/publish_slo_report.py).
    The same run + finish time again replaces the stored copy."""
    finished = str(report.get("finished") or "")
    if not finished or not str(report.get("run") or "").strip():
        raise ValueError("A report needs a run name and a finish time.")
    db.execute(
        INSERT_SQL,
        {"run": str(report["run"])[:120], "finished": finished, "report": json.dumps(report, default=str)},
    )
