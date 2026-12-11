"""
The eval_reports table (migration 0019) on a real database: only admins and reviewers can read it,
the app role cannot write it, and Operations picks the newest report (database or shipped file).

Runs as `pilot_app` inside ONE transaction that is rolled back (the owner inserts first, in the same
transaction). Skipped when no database is configured (tests/integration/db_target.py).
"""

import json
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import Settings
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_roles, set_current_user
from app.repositories import eval_report_repository
from app.services import admin_service, review_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)

FUTURE = "2999-01-01T00:00:00+00:00"  # newer than any real run, so this test's row is "the latest"


@pytest.fixture(autouse=True)
def staff_roles(monkeypatch):
    s = Settings(_env_file=None, admin_roles="admin-aim", reviewer_roles="reviewer-aim")  # type: ignore[call-arg]
    monkeypatch.setattr(roles, "get_settings", lambda: s)


@pytest.fixture()
def db():
    url = (OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as session:
        run = f"test-{uuid.uuid4().hex[:8]}"
        eval_report_repository.add(  # as the owner, like run_evals.py / publish_slo_report.py
            session,
            {
                "run": run,
                "finished": FUTURE,
                "slo": {
                    "plan_latency": {
                        "label": "Plan p95",
                        "group": "Speed",
                        "kind": "seconds",
                        "target": 30,
                        "value": 25.0,
                        "status": "PASS",
                        "display": "25 s",
                    }
                },
                "worst": [{"id": "G099", "failed": {"plan_quality": "thin plan"}}],
            },
        )
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session, run
        session.rollback()
    engine.dispose()


def _person(db: Session, *names: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|evalrep-{uuid.uuid4().hex[:8]}", None, "Ops")
    ctx = UserContext(db=db, user_id=user_id, roles=frozenset(names))
    set_current_user(db, user_id)
    granted = (["admin"] if "admin-aim" in names else []) + (
        ["reviewer"] if {"admin-aim", "reviewer-aim"} & set(names) else []
    )
    set_current_roles(db, granted)
    return ctx


def test_a_normal_user_reads_nothing_and_cannot_write(db):
    session, _ = db
    _person(session)
    assert eval_report_repository.latest(session) is None
    with pytest.raises(DBAPIError):
        with session.begin_nested():
            eval_report_repository.add(session, {"run": "x", "finished": FUTURE})


def test_admin_gets_the_database_report_normalised(db, tmp_path):
    session, run = db
    admin = _person(session, "admin-aim")
    older_file = tmp_path / "slo_latest.json"
    older_file.write_text(json.dumps({"run": "shipped", "finished": "2026-01-01T00:00:00+00:00"}), "utf-8")
    report = admin_service.latest_slo_report(admin, older_file)
    assert report is not None and report["run"] == run
    assert report["slo"]["plan_latency"]["failing"] == []  # the field the page crashed on


def test_reviewers_queue_uses_the_database_report(db, tmp_path):
    session, run = db
    reviewer = _person(session, "reviewer-aim")
    queue = review_service.review_queue(reviewer, report=tmp_path / "none.json")
    assert queue.run == run
    assert any(i.category.startswith("G099") for i in queue.items)
