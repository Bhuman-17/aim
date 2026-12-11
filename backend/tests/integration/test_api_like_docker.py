"""
Runs the API the way the Dockerfile does and opens Operations as an admin, end to end over HTTP.

The image is `COPY . .` of the backend folder as Git has it (Render builds from the repository), then
`uvicorn app.main:app`, with settings from the environment only (no .env file in the image). So this
test copies ONLY the Git-tracked backend files to a temporary folder, starts uvicorn there with this
interpreter, and calls the endpoints. It catches what unit tests can't: a report or module that is
on my disk but not in Git, a path that only works from the repo, a startup error.

(Production crash, 11 Dec 2026: Operations showed "This part couldn't load". The report was in the
image, but its speed rows had no `failing` list; admin_service.normalise() fixes the shape.)

Needs the database (sign-in creates the user): skipped without one. The test user ("test|docker-...")
is deleted at the end, so conftest.py's leftover check stays green.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.db.session import add_connect_retry
from tests.integration.db_target import OWNER_URL, SKIP_REASON

pytestmark = pytest.mark.skipif(not OWNER_URL, reason=SKIP_REASON)

BACKEND = Path(__file__).resolve().parents[2]


def _tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", "."], cwd=BACKEND, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return [f for f in out.split("\0") if f]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _get(url: str, timeout: float = 30) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - localhost only
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def test_operations_works_from_the_files_the_image_has(tmp_path):
    files = _tracked_files()
    assert "app/reports/slo_latest.json" in files, "the SLO report must be in Git, or the image won't have it"
    image = tmp_path / "app-image"
    for name in files:
        target = image / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BACKEND / name, target)

    settings = get_settings()
    sub = f"test|docker-{uuid.uuid4().hex[:8]}"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DB_", "LOCAL_", "AUTH_", "APP_ENV"))}
    env.update(
        APP_ENV="development",
        AUTH_MODE="local",
        LOCAL_USER_SUB=sub,
        LOCAL_USER_ROLES="admin-aim",
        ADMIN_ROLES="admin-aim",
        REVIEWER_ROLES="reviewer-aim",
        DB_URL=settings.db_url,
        DB_MIGRATION_URL=settings.db_migration_url,
        DB_FORCE_IPV4="true" if settings.db_force_ipv4 else "false",
        PYTHONDONTWRITEBYTECODE="1",
    )
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=image,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}/api/v1"
    try:
        deadline = time.monotonic() + 90
        while True:
            assert proc.poll() is None, proc.stdout.read().decode("utf-8", "replace")[-2000:]  # type: ignore[union-attr]
            try:
                if _get(f"{base}/health", timeout=2)[0] == 200:
                    break
            except OSError:
                pass
            assert time.monotonic() < deadline, "the API did not start in 90 s"
            time.sleep(0.5)
        status, body = _get(f"{base}/admin/slo-report", timeout=120)
        assert status == 200, body[:500]
        import json

        report = json.loads(body)["report"]
        assert report is not None and report["slo"]
        assert all(isinstance(row["failing"], list) for row in report["slo"].values())
        status, body = _get(f"{base}/admin/review-queue", timeout=120)
        assert status == 200, body[:500]
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        url = (OWNER_URL or "").replace("postgresql://", "postgresql+psycopg://", 1)
        engine = create_engine(url)
        add_connect_retry(engine)
        with engine.begin() as db:
            owned = "(SELECT id FROM users WHERE auth_sub = :sub)"
            db.execute(text(f"DELETE FROM spaces WHERE owner_id IN {owned}"), {"sub": sub})
            db.execute(text("DELETE FROM users WHERE auth_sub = :sub"), {"sub": sub})
        engine.dispose()
