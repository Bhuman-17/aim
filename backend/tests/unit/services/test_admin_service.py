"""
Tests for services/admin_service.py: the latest SLO report is for admins only; the review queue is
for reviewers (services/review_service.py) and carries no cost or SLO data.
"""

import json
import uuid

import pytest

from app.core import roles
from app.core.config import Settings
from app.core.errors import ForbiddenError, NotFoundError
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


def test_others_get_403_and_no_report_is_404(tmp_path):
    with pytest.raises(ForbiddenError):
        admin_service.latest_slo_report(ctx("user-aim"), tmp_path / "x.json")
    with pytest.raises(NotFoundError):
        admin_service.latest_slo_report(ctx("admin-aim"), tmp_path / "missing.json")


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
