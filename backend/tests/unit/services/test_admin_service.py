"""
Tests for services/admin_service.py: the latest SLO report is for admins only; the review queue is
for reviewers (services/review_service.py) and carries no cost or SLO data.
"""

import json
import uuid

import pytest

from app.core import roles
from app.core.config import Settings
from app.core.errors import ForbiddenError
from app.core.user_context import UserContext
from app.services import admin_service


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    s = Settings(_env_file=None, admin_roles="admin-aim", reviewer_roles="reviewer-aim")  # type: ignore[call-arg]
    monkeypatch.setattr(roles, "get_settings", lambda: s)


def ctx(*names: str) -> UserContext:
    return UserContext(db=None, user_id=uuid.uuid4(), roles=frozenset(names))  # type: ignore[arg-type]


def test_admin_gets_the_report(tmp_path):
    path = tmp_path / "slo_latest.json"
    path.write_text(
        json.dumps({"run": "baseline", "slo": {"routing": {"status": "BLOCKED"}}}), encoding="utf-8"
    )
    assert admin_service.latest_slo_report(ctx("admin-aim"), path)["run"] == "baseline"


def test_others_get_403_and_no_report_is_none(tmp_path):
    with pytest.raises(ForbiddenError):
        admin_service.latest_slo_report(ctx("user-aim"), tmp_path / "x.json")
    assert admin_service.latest_slo_report(ctx("admin-aim"), tmp_path / "missing.json") is None
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert admin_service.latest_slo_report(ctx("admin-aim"), broken) is None


def test_speed_rows_without_failing_no_longer_break_the_page(tmp_path):
    """Production crash, 11 Dec 2026: the speed SLO rows had no `failing` list and the SLO tab threw."""
    path = tmp_path / "slo_latest.json"
    speed = {
        "label": "Full plan latency (p95)",
        "group": "Speed",
        "kind": "seconds",
        "target": 30,
        "measured": 44,
        "value": 284.16,
        "status": "FAIL",
        "display": "284.16 s",
    }
    blocked = {"label": "Routing", "kind": "rate", "target": 90, "status": "BLOCKED", "note": "no items"}
    path.write_text(
        json.dumps({"run": "night", "slo": {"plan_latency": speed, "routing": blocked}}), encoding="utf-8"
    )
    report = admin_service.latest_slo_report(ctx("admin-aim"), path)
    assert report is not None
    for row in report["slo"].values():
        assert isinstance(row["failing"], list) and row["group"] and row["status"] in admin_service.STATUSES
    assert report["slo"]["routing"]["display"] is None and report["slo"]["routing"]["group"] == "Other"
    assert report["counts"] == {"PASS": 0, "LIMITED": 0, "FAIL": 1, "BLOCKED": 1}
    assert report["cost"] == {"spent_usd": 0.0, "cap_usd": 0.0, "calls": 0, "tokens": {}}


def test_the_shipped_report_is_complete_after_normalising():
    report = admin_service.latest_slo_report(ctx("admin-aim"))
    assert report is not None and report["slo"]
    assert all(isinstance(r["failing"], list) for r in report["slo"].values())


def test_failed_eval_items_carry_no_admin_data(tmp_path):
    path = tmp_path / "slo_latest.json"
    path.write_text(
        json.dumps(
            {
                "run": "baseline",
                "cost": {"usd": 0.47},
                "worst": [{"id": "G001", "error": None, "failed": {"plan_quality": "x" * 900}}],
            }
        ),
        encoding="utf-8",
    )
    run, items = admin_service.failed_eval_items(path)
    assert run == "baseline" and "cost" not in json.dumps(items)
    assert items[0]["checks"][0]["check"] == "plan_quality"
    assert len(items[0]["checks"][0]["reason"]) == admin_service.MAX_REASON
    assert admin_service.failed_eval_items(tmp_path / "missing.json") == (None, [])  # before the first run
