"""public_service.py — What the public pages may get before anyone signs in: the support email on the
Contact page (SUPPORT_EMAIL), and a short-lived token for the read-only demo ("Explore a demo").
Nothing about any user is ever returned here.

Called by: api/routes/public_routes.py.  Calls: core/config.py (Settings), core/demo.py.
Tested in: tests/unit/api/test_public_routes.py.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.core import demo
from app.core.config import Settings
from app.core.errors import NotFoundError


def contact(settings: Settings) -> dict[str, str | None]:
    email = settings.support_email.strip()
    return {"support_email": email if "@" in email else None}


def start_demo(settings: Settings, now: datetime | None = None) -> dict[str, str]:
    """A demo token, when the demo is switched on (DEMO_ENABLED and a DEMO_TOKEN_SECRET)."""
    if not demo.demo_ready(settings):
        raise NotFoundError("Demo")
    token, expires = demo.mint_token(settings, now or datetime.now(UTC))
    return {"token": token, "expires_at": expires.isoformat()}
