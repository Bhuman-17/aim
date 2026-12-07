"""
health_routes.py — Health checks for the host (Render) and for people.

  GET /api/v1/health        liveness: the process answers. No database, no login, so it answers
                            even when Postgres is down (use it to decide "restart the container?").
  GET /api/v1/health/ready  readiness: the database is reachable as the app role (SELECT 1).
                            200 {"status": "ok"} or 503 {"status": "unavailable"}. No login, no data.

Called by: app/main.py registers the router
Calls:     services/health_service.py (ready only)
Tested in: tests/unit/api/test_app_security.py
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.services import health_service

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def ready() -> JSONResponse:
    if health_service.database_ready():
        return JSONResponse({"status": "ok", "database": "ok"})
    return JSONResponse({"status": "unavailable", "database": "unreachable"}, status_code=503)
