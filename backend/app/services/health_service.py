"""
health_service.py — Readiness: is the database reachable? (Liveness needs no service: /health.)

Called by: api/routes/health_routes.py (GET /api/v1/health/ready)
Calls:     db/session.py open_session, repositories/health_repository.py
Tested in: tests/unit/api/test_app_security.py

Never raises: any failure means "not ready". The reason is logged as the exception class only,
because a connection error can contain the database address.
"""

from __future__ import annotations

import logging

from app.db.session import open_session
from app.repositories import health_repository

log = logging.getLogger(__name__)


def database_ready() -> bool:
    try:
        with open_session() as db:
            return health_repository.ping(db)
    except Exception as error:  # noqa: BLE001 — readiness must answer, not crash
        log.warning("readiness: database unreachable (%s)", type(error).__name__)
        return False
