"""test_evidence.py — The crew's evidence readers pick the newest full report and summarise it."""

from __future__ import annotations

import json
import os
from pathlib import Path

from improvement_crew import evidence

REPORT = {
    "run": "r2",
    "commit": "abc1234",
    "slo": {
        "plan_quality": {"label": "Plan quality", "status": "PASS", "display": "89.6%", "target": 80, "failing": []},
        "link_validity": {"label": "Link validity", "status": "FAIL", "display": "20.0%", "target": 90, "failing": ["G008"]},
    },
    "worst": [{"id": "G008", "failed": {"link_validity": "irctc refuses automated checks"}}],
}


def _write(path: Path, data: object, age: int) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")
    os.utime(path, (1_700_000_000 + age, 1_700_000_000 + age))


def test_latest_full_report_is_picked(tmp_path: Path) -> None:
    _write(tmp_path / "old.json", {**REPORT, "run": "r1"}, age=1)
    _write(tmp_path / "new.json", REPORT, age=2)
    _write(tmp_path / "newest-but-partial.json", {"items": []}, age=3)  # no SLO table: not a full run
    quick = {**REPORT, "slo": {k: {**v, "status": "BLOCKED"} for k, v in REPORT["slo"].items()}}
    _write(tmp_path / "quick-rerun.json", quick, age=4)  # a 2-item re-run: every SLO blocked
    assert evidence.latest_report(tmp_path) == tmp_path / "new.json"


def test_crew_report_env_picks_a_report_by_hand(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CREW_REPORT", str(tmp_path / "chosen.json"))
    assert evidence.latest_report(tmp_path) == tmp_path / "chosen.json"


def test_summaries_name_status_target_and_failing_items(tmp_path: Path) -> None:
    path = tmp_path / "r.json"
    _write(path, REPORT, age=1)
    table = evidence.slo_summary(path)
    assert "Run r2 (commit abc1234)" in table
    assert "- link_validity [FAIL] Link validity: 20.0% (target 90); failing: G008" in table
    assert evidence.failing_items(path) == "- G008: link_validity: irctc refuses automated checks"


def test_missing_files_are_said_plainly(tmp_path: Path) -> None:
    assert evidence.latest_report(tmp_path) is None
    assert evidence.safety_summary(tmp_path) == "(no red-team report)"
    assert evidence.known_bugs(tmp_path) == "(no docs/BUGS.md)"
