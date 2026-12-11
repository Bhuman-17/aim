"""
test_scheduler.py — jobs/reminders.py: the scheduler only starts when enabled; one user's failure
doesn't stop the others.
"""

import uuid
from contextlib import contextmanager
from types import SimpleNamespace

from app.jobs import reminders


def test_disabled_scheduler_does_not_start(monkeypatch):
    monkeypatch.setattr(reminders, "get_settings", lambda: SimpleNamespace(reminder_engine_enabled=False))
    assert reminders.start_scheduler() is None
    reminders.stop_scheduler(None)  # nothing to stop


def test_enabled_scheduler_runs_one_job_and_stops(monkeypatch):
    settings = SimpleNamespace(reminder_engine_enabled=True, reminder_interval_minutes=5, demo_enabled=False)
    monkeypatch.setattr(reminders, "get_settings", lambda: settings)
    scheduler = reminders.start_scheduler()
    try:
        assert scheduler is not None and scheduler.running
        (job,) = scheduler.get_jobs()
        assert job.id == reminders.JOB_ID and job.max_instances == 1 and job.coalesce
    finally:
        reminders.stop_scheduler(scheduler)


def test_the_demo_reset_runs_nightly_only_when_the_demo_is_on(monkeypatch):
    settings = SimpleNamespace(reminder_engine_enabled=True, reminder_interval_minutes=5, demo_enabled=True)
    monkeypatch.setattr(reminders, "get_settings", lambda: settings)
    scheduler = reminders.start_scheduler()
    try:
        assert scheduler is not None
        ids = sorted(job.id for job in scheduler.get_jobs())
        assert ids == sorted([reminders.JOB_ID, reminders.demo_reset.JOB_ID])
    finally:
        reminders.stop_scheduler(scheduler)


def test_one_failing_user_does_not_stop_the_rest(monkeypatch):
    users = [uuid.uuid4(), uuid.uuid4()]

    @contextmanager
    def session():
        yield SimpleNamespace()

    monkeypatch.setattr(reminders.reminder_repository, "reminder_user_ids", lambda db: users)
    monkeypatch.setattr(reminders, "set_current_user", lambda db, uid: setattr(db, "uid", uid))
    monkeypatch.setattr(reminders.user_repository, "get_user", lambda db, uid: None)

    def run_for_user(ctx, mailer):
        if ctx.user_id == users[0]:
            raise RuntimeError("boom")
        return SimpleNamespace(created=2)

    monkeypatch.setattr(reminders.reminder_service, "run_for_user", run_for_user)
    assert reminders.run_all(None, session=session) == 2
