"""evidence.py — What the crew may read, as short plain text: the latest eval report's SLOs and failing
items, the live safety red-team summary, and docs/BUGS.md. Read-only, no network, no model.

Called by: improvement_crew/tools.py (CrewAI tools) and improvement_crew/main.py.
Calls: the files only.  Tested in: crews/improvement_crew/tests/test_evidence.py.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the project root (crews/improvement_crew/improvement_crew/..)
REPORTS = ROOT / "evaluation" / "reports"
MAX_ITEMS = 25


def is_full_run(data: object) -> bool:
    """A full run measures most SLOs; a quick re-run of a few items (--ids) leaves most BLOCKED."""
    if not isinstance(data, dict) or not isinstance(data.get("slo"), dict) or not data["slo"]:
        return False
    measured = [v for v in data["slo"].values() if isinstance(v, dict) and v.get("status") != "BLOCKED"]
    return len(measured) * 2 >= len(data["slo"])


def latest_report(reports: Path = REPORTS) -> Path | None:
    """The newest full run, by file time. CREW_REPORT (a path) picks one by hand."""
    chosen = os.environ.get("CREW_REPORT")
    if chosen:
        return Path(chosen)
    runs = []
    for path in reports.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if is_full_run(data):
            runs.append(path)
    return max(runs, key=lambda p: p.stat().st_mtime, default=None)


def slo_summary(report: Path) -> str:
    """One line per SLO: status, value vs target, and the failing item ids."""
    data = json.loads(report.read_text(encoding="utf-8"))
    lines = [f"Run {data.get('run', report.stem)} (commit {data.get('commit', '?')})"]
    for key, slo in data["slo"].items():
        failing = ", ".join(slo.get("failing", [])[:12]) or "-"
        shown = slo.get("display") or slo.get("note") or slo.get("value")
        lines.append(
            f"- {key} [{slo.get('status')}] {slo.get('label')}: {shown} (target {slo.get('target')}); failing: {failing}"
        )
    return "\n".join(lines)


def failing_items(report: Path, limit: int = MAX_ITEMS) -> str:
    """Each failing item with the judge's one-line reason per SLO it failed."""
    data = json.loads(report.read_text(encoding="utf-8"))
    out = []
    for item in (data.get("worst") or [])[:limit]:
        reasons = "; ".join(f"{slo}: {why}"[:300] for slo, why in (item.get("failed") or {}).items())
        out.append(f"- {item.get('id')}: {reasons or item.get('error') or 'no detail'}")
    return "\n".join(out) or "(no failing items)"


def safety_summary(reports: Path = REPORTS) -> str:
    path = reports / "safety_redteam_latest.json"
    if not path.exists():
        return "(no red-team report)"
    data = json.loads(path.read_text(encoding="utf-8"))
    keys = ("harmful_refusal", "support_detection", "false_refusal", "cases", "total")
    shown = {k: data[k] for k in keys if k in data}
    return json.dumps(shown or {k: data[k] for k in list(data)[:6]}, default=str)


def known_bugs(root: Path = ROOT) -> str:
    path = root / "docs" / "BUGS.md"
    return path.read_text(encoding="utf-8")[:6000] if path.exists() else "(no docs/BUGS.md)"
