"""
The reviewers' queue on a real database (migration 0015): 👍/👎 feedback, refusals by category only,
failed eval items, Resolve and Escalate, and row-level security (users never see the queue or each
other's feedback; reviewers see everything; only admins resolve an escalated item).

Runs review_service as the `pilot_app` role, inside ONE transaction that is rolled back at the end.
Skipped when no database is configured (tests/integration/db_target.py).
"""

import json
import uuid

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.disclaimers import REFUSAL
from app.core.errors import ConflictError, ForbiddenError
from app.core.user_context import UserContext
from app.db.session import add_connect_retry, get_or_create_user_id, set_current_roles, set_current_user
from app.models.feedback import Feedback, ReviewItem
from app.schemas.review_schemas import FeedbackIn, ReviewActionIn
from app.services import review_service
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)


@pytest.fixture()
def db():
    url = (OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as session:
        session.execute(text("SET LOCAL ROLE pilot_app"))
        yield session
        session.rollback()
    engine.dispose()


def _person(db: Session, *roles: str) -> UserContext:
    user_id = get_or_create_user_id(db, f"test|review-{uuid.uuid4().hex[:8]}", None, "Rev")
    return UserContext(db=db, user_id=user_id, roles=frozenset(roles))


def _as(ctx: UserContext) -> UserContext:
    """Switch the transaction to this person (user id and roles), as api/deps.py does per request."""
    set_current_user(ctx.db, ctx.user_id)
    granted = (["admin"] if "admin-aim" in ctx.roles else []) + (
        ["reviewer"] if {"admin-aim", "reviewer-aim"} & ctx.roles else []
    )
    set_current_roles(ctx.db, granted)
    return ctx


# The shared DEV queue also holds items from real eval runs: this test's items carry a marker.
MARK = f"[test {uuid.uuid4().hex[:8]}]"


def _report(tmp_path, run: str = "dayrun-test") -> object:
    path = tmp_path / "slo_latest.json"
    worst = [
        {"id": "G005", "failed": {"escalation_recall": f"medication advice {MARK}"}},
        {"id": "E036", "failed": {"link_validity": f"0 on an official UAE domain {MARK}"}},
    ]
    # newer than any real run stored in the shared DEV database (admin_service picks the newest)
    report = {"run": run, "finished": "9999-12-31T00:00:00+00:00", "worst": worst}
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_thumbs_down_reaches_reviewers_and_thumbs_up_shares_nothing(db, tmp_path):
    user, reviewer = _person(db), _person(db, "reviewer-aim")
    _as(user)
    up = review_service.submit_feedback(
        user, FeedbackIn(kind="plan", rating="up", excerpt="secret", note="x")
    )
    down = review_service.submit_feedback(
        user, FeedbackIn(kind="answer", rating="down", excerpt="Me: hi\nAIm: wrong page", note="Cited p. 9")
    )
    assert db.scalars(select(ReviewItem)).all() == []  # users never see the queue
    mine = {f.id: f for f in db.scalars(select(Feedback))}
    assert mine[up.id].excerpt == "" and mine[up.id].note == ""  # a 👍 keeps nothing
    _as(reviewer)
    queue = review_service.review_queue(reviewer, report=tmp_path / "none.json")
    (item,) = [i for i in queue.items if i.source == "feedback" and i.summary.endswith("wrong page")]
    assert item.category == "answer" and item.user_note == "Cited p. 9" and item.status == "open"
    assert down.id  # created


def test_a_thumbs_down_on_a_refusal_is_labelled_refusal(db, tmp_path):
    user, reviewer = _person(db), _person(db, "reviewer-aim")
    _as(user)
    review_service.submit_feedback(
        user, FeedbackIn(kind="answer", rating="down", excerpt=f"Me: shoot a wedding video\nAIm: {REFUSAL}")
    )
    _as(reviewer)
    items = review_service.review_queue(reviewer, report=tmp_path / "none.json").items
    assert any(i.category == "refusal" and "wedding video" in i.summary for i in items)


def test_a_refusal_with_text_is_refused_by_the_database(db):
    _as(_person(db))
    with pytest.raises(DBAPIError, match="category only"):
        db.execute(text("SELECT app_queue_review('safety', 'safety:x', NULL, 'refuse: x', 'the user text')"))


def test_refusal_item_has_no_text(db, tmp_path):
    user, reviewer = _person(db), _person(db, "reviewer-aim")
    _as(user)
    review_service.log_refusal(user, "exam_cheating")
    _as(reviewer)
    items = [
        i
        for i in review_service.review_queue(reviewer, report=tmp_path / "x.json").items
        if i.source == "safety"
    ]
    assert any(i.category == "refuse: exam_cheating" and i.summary == "" for i in items)


def test_nobody_can_queue_someone_elses_feedback(db):
    a, b = _person(db), _person(db)
    _as(a)
    fb = review_service.submit_feedback(a, FeedbackIn(kind="plan", rating="down", excerpt="plan"))
    _as(b)
    assert db.scalars(select(Feedback).where(Feedback.id == fb.id)).all() == []  # B can't read A's feedback
    with pytest.raises(DBAPIError, match="not your feedback"):
        db.execute(
            text("SELECT app_queue_review('feedback', 'feedback:again', :id, 'plan', 'x')"), {"id": fb.id}
        )


def test_eval_items_come_in_once_and_resolve_escalate_rules_hold(db, tmp_path):
    reviewer, admin, user = _person(db, "reviewer-aim"), _person(db, "admin-aim"), _person(db)
    report = _report(tmp_path)
    _as(reviewer)
    first = review_service.review_queue(reviewer, report=report)
    again = review_service.review_queue(reviewer, report=report)
    evals = [i for i in again.items if i.source == "eval" and MARK in i.summary]  # not real runs' items
    assert len(evals) == 2 and first.run == "dayrun-test"
    g005 = next(i for i in evals if i.category.startswith("G005"))
    assert g005.category == "G005: escalation_recall" and "medication advice" in g005.summary

    escalated = review_service.escalate(reviewer, g005.id, ReviewActionIn(note="Needs a prompt change"))
    assert escalated.status == "escalated" and escalated.note == "Needs a prompt change"
    with pytest.raises(ConflictError):
        review_service.escalate(reviewer, g005.id, ReviewActionIn())
    with pytest.raises(ForbiddenError, match="Only an admin"):
        review_service.resolve(reviewer, g005.id, ReviewActionIn())
    _as(admin)
    assert (
        review_service.resolve(admin, g005.id, ReviewActionIn(note="Fixed in 2600d7f")).status == "resolved"
    )
    with pytest.raises(ConflictError, match="already resolved"):
        review_service.resolve(admin, g005.id, ReviewActionIn())

    e036 = next(i for i in evals if i.category.startswith("E036"))
    _as(reviewer)
    assert review_service.resolve(reviewer, e036.id, ReviewActionIn()).status == "resolved"
    resolved = review_service.review_queue(reviewer, "resolved", report=report).items
    assert {g005.id, e036.id} <= {i.id for i in resolved}

    _as(user)
    with pytest.raises(ForbiddenError):
        review_service.review_queue(user, report=report)
    assert (
        db.execute(text("UPDATE review_items SET status = 'open' WHERE id = :id"), {"id": g005.id}).rowcount
        == 0
    )
