"""public_routes.py — Public, no-login answers for the pages shown before sign-in.

  GET  /api/v1/public/contact   {"support_email": "..."} or null when SUPPORT_EMAIL isn't set.
  POST /api/v1/public/demo      {"token", "expires_at"} for the read-only demo; 404 when it is off.
                                (core/abuse_guard.py limits /public/* per IP.)

Called by: app/main.py registers the router; frontend pages/LegalPage.tsx (Contact page),
           auth/demo.ts (Explore a demo).
Calls:     services/public_service.py.
Tested in: tests/unit/api/test_public_routes.py
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.services import public_service

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/contact")
def contact(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, str | None]:
    return public_service.contact(settings)


@router.post("/demo")
def start_demo(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, str]:
    return public_service.start_demo(settings)
