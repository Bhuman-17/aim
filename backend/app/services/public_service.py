"""public_service.py — Facts the public pages may show before anyone signs in (today: the support email
on the Contact page, from SUPPORT_EMAIL). Nothing about any user is ever returned here.

Called by: api/routes/public_routes.py.  Calls: core/config.py (Settings).
Tested in: tests/unit/api/test_public_routes.py.
"""

from __future__ import annotations

from app.core.config import Settings


def contact(settings: Settings) -> dict[str, str | None]:
    email = settings.support_email.strip()
    return {"support_email": email if "@" in email else None}
