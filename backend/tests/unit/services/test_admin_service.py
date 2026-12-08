"""
Tests for services/admin_service.py: the latest SLO report is for admins only; the review queue is
for reviewers and admins and carries no cost or SLO data.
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


def test_review_queue_for_reviewers_only_without_admin_data(tmp_path):
    path = tmp_path / "slo_latest.json"
    path.write_text(
        json.dumps(
            {
                "run": "r1",
                "finished": "2026-12-09T01:00:00+00:00",
                "cost": {"spent_usd": 1.2},
                "worst": [{"id": "G001", "error": None, "failed": {"plan_quality": "x" * 900}}],
            }
        ),
        encoding="utf-8",
    )
    queue = admin_service.review_queue(ctx("reviewer-aim"), path)
    assert queue["run"] == "r1" and "cost" not in queue
    (item,) = queue["items"]
    assert item["id"] == "G001" and item["checks"][0]["check"] == "plan_quality"
    assert len(item["checks"][0]["reason"]) == admin_service.MAX_REASON
    assert admin_service.review_queue(ctx("admin-aim"), path)["items"]  # admins may review too
    with pytest.raises(ForbiddenError):
        admin_service.review_queue(ctx("user-aim"), path)
