"""
admin_routes.py — Operations endpoints for AIm admins (role admin-aim).

Called by: frontend Operations page (SLOs tab)
Calls:     services/admin_service.py
Tested in: tests/unit/services/test_admin_service.py, tests/unit/api/test_app_security.py (route list)
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.services import admin_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/slo-report")
def slo_report(ctx: UserContext = Depends(get_user_context)) -> dict[str, Any]:
    """The latest SLO report (403 unless the token has an admin role; 404 before the first run)."""
    return admin_service.latest_slo_report(ctx)
