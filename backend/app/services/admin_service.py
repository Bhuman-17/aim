"""
admin_service.py — Operations data: the latest SLO report from the evaluation runs (admins) and
the items that failed in it (for the reviewers' queue, services/review_service.py).

Called by: api/routes/admin_routes.py (GET /api/v1/admin/slo-report), services/review_service.py
Calls:     core/roles.py, repositories/eval_report_repository.py; reads app/reports/slo_latest.json
Tested in: tests/unit/services/test_admin_service.py, tests/integration/test_eval_reports.py,
           tests/integration/test_api_like_docker.py

Where the report comes from: the newest of (a) the `eval_reports` table (migration 0019; written by
evaluation/run_evals.py and scripts/publish_slo_report.py) and (b) app/reports/slo_latest.json, which
ships inside the API image. No report anywhere -> None, and the page shows a friendly empty state.

Every report goes through normalise() first: older runs left fields out (the speed SLOs had no
`failing` list, a BLOCKED row has no `display`), and the Operations page crashed on them in
production ("This part couldn't load", 11 Dec 2026). The page now gets the same shape every time.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core import roles
from app.core.user_context import UserContext
from app.repositories import eval_report_repository

log = logging.getLogger(__name__)

REPORT_FILE = Path(__file__).resolve().parents[1] / "reports" / "slo_latest.json"
STATUSES = ("PASS", "LIMITED", "FAIL", "BLOCKED")
MAX_REASON = 300


def _read_file(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("The SLO report file %s could not be read.", path.name)
        return None
    return data if isinstance(data, dict) else None


def _number(value: Any, default: float = 0.0) -> float:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else default


def normalise(raw: dict[str, Any]) -> dict[str, Any]:
    """The report with every field the page reads, whatever run wrote it."""
    slo: dict[str, dict[str, Any]] = {}
    for key, row in (raw.get("slo") or {}).items():
        if not isinstance(row, dict):
            continue
        status = row.get("status") if row.get("status") in STATUSES else "BLOCKED"
        value = row.get("value") if isinstance(row.get("value"), int | float) else None
        slo[str(key)] = {
            "label": str(row.get("label") or key),
            "group": str(row.get("group") or "Other"),
            "kind": str(row.get("kind") or "rate"),
            "target": _number(row.get("target")),
            "measured": int(_number(row.get("measured"))),
            "value": value,
            "display": str(row["display"]) if row.get("display") is not None else None,
            "status": status,
            "failing": [str(i) for i in row.get("failing") or [] if i is not None],
            "note": str(row["note"])[:MAX_REASON] if row.get("note") else None,
        }
    counts = {s: sum(1 for r in slo.values() if r["status"] == s) for s in STATUSES}
    cost: dict[str, Any] = raw["cost"] if isinstance(raw.get("cost"), dict) else {}
    tokens = {
        str(model): {f: int(_number((t or {}).get(f))) for f in ("input", "cached", "output", "calls")}
        for model, t in (cost.get("tokens") or {}).items()
        if isinstance(t, dict)
    }
    agreement = raw.get("judge_agreement")
    return {
        "run": str(raw.get("run") or "unnamed run"),
        "finished": str(raw.get("finished") or ""),
        "commit": str(raw.get("commit") or ""),
        "models": {str(k): str(v) for k, v in (raw.get("models") or {}).items()},
        "cost": {
            "spent_usd": _number(cost.get("spent_usd")),
            "cap_usd": _number(cost.get("cap_usd")),
            "calls": int(_number(cost.get("calls"))),
            "tokens": tokens,
        },
        "slo": slo,
        "counts": counts,
        "worst": [w for w in raw.get("worst") or [] if isinstance(w, dict)],
        "judge_agreement": agreement if isinstance(agreement, int | float) else None,
    }


def _newest(db: Session | None, path: Path) -> dict[str, Any] | None:
    """The newest of the database report (if the caller may read it) and the shipped file."""
    found = [
        r for r in (eval_report_repository.latest(db) if db is not None else None, _read_file(path)) if r
    ]
    if not found:
        return None
    return max(found, key=lambda r: str(r.get("finished") or ""))


def latest_slo_report(ctx: UserContext, path: Path = REPORT_FILE) -> dict[str, Any] | None:
    """The latest report for an admin (403 for anyone else); None before the first run."""
    roles.require_admin(ctx)
    raw = _newest(ctx.db, path)
    return normalise(raw) if raw else None


def failed_eval_items(
    path: Path = REPORT_FILE, db: Session | None = None
) -> tuple[str | None, list[dict[str, Any]]]:
    """(run name, the eval items that failed in the latest full run): ids, check names and the runner's
    short reasons only, no costs, tokens or SLO targets. (None, []) before the first run.
    services/review_service.py puts them in the reviewers' queue."""
    raw = _newest(db, path)
    if not raw:
        return None, []
    items = []
    for item in raw.get("worst") or []:
        if not isinstance(item, dict):
            continue
        failed = item.get("failed") or {}
        items.append(
            {
                "id": str(item.get("id", "")),
                "error": item.get("error"),
                "checks": [{"check": str(k), "reason": str(v)[:MAX_REASON]} for k, v in failed.items()],
            }
        )
    return raw.get("run"), items
