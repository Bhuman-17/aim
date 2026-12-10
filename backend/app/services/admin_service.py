"""
admin_service.py — Operations data: the latest SLO report from the evaluation runs (admins) and
the items that failed in it (for the reviewers' queue, services/review_service.py).

Called by: api/routes/admin_routes.py (GET /api/v1/admin/slo-report), services/review_service.py
Calls:     core/roles.py; reads app/reports/slo_latest.json
Tested in: tests/unit/services/test_admin_service.py

evaluation/run_evals.py writes app/reports/slo_latest.json after every full run (the SLO table,
the worst items and the run's cost; no user data). It ships inside the API image, so production
shows the report of the code it runs. No report yet -> 404 with a clear message.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core import roles
from app.core.errors import NotFoundError
from app.core.user_context import UserContext

REPORT_FILE = Path(__file__).resolve().parents[1] / "reports" / "slo_latest.json"


MAX_REASON = 300


def _read(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise NotFoundError("SLO report")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def latest_slo_report(ctx: UserContext, path: Path = REPORT_FILE) -> dict[str, Any]:
    roles.require_admin(ctx)
    return _read(path)


def failed_eval_items(path: Path = REPORT_FILE) -> tuple[str | None, list[dict[str, Any]]]:
    """(run name, the eval items that failed in the latest full run): ids, check names and the runner's
    short reasons only, no costs, tokens or SLO targets. ([], None) before the first run.
    services/review_service.py puts them in the reviewers' queue."""
    if not path.is_file():
        return None, []
    data = _read(path)
    items = []
    for item in data.get("worst") or []:
        failed = item.get("failed") or {}
        items.append(
            {
                "id": str(item.get("id", "")),
                "error": item.get("error"),
                "checks": [{"check": str(k), "reason": str(v)[:MAX_REASON]} for k, v in failed.items()],
            }
        )
    return data.get("run"), items
