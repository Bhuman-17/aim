"""
health_routes.py — "Is the API up?" Used by Render's health check and the smoke test.

Called by: app/main.py registers the router
Calls:     nothing (no database, no login), so it answers even when Postgres is down
Tested in: tests/integration/test_health.py
"""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
