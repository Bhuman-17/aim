"""
admin_service.py — Operations data for admins: the latest SLO report from the evaluation runs.

Called by: api/routes/admin_routes.py (GET /api/v1/admin/slo-report)
Calls:     core/roles.py (admin only); reads app/reports/slo_latest.json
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


def latest_slo_report(ctx: UserContext, path: Path = REPORT_FILE) -> dict[str, Any]:
    roles.require_admin(ctx)
    if not path.is_file():
        raise NotFoundError("SLO report")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data
