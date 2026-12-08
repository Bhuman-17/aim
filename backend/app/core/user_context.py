"""
user_context.py — "Who is asking, and their database session", passed to every service.

Called by: api/deps.py creates it; every service function receives it as `ctx`
Calls:     nothing
Tested in: (a plain data holder; covered by service tests)

Bundling the two means a service can never accidentally use a database session that
belongs to a different user: the session already has row-level security set for `user_id`.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class UserContext:
    db: Session
    user_id: uuid.UUID
    timezone: str = "Asia/Kolkata"
    roles: frozenset[str] = frozenset()  # from the sign-in token (core/roles.py decides what they allow)

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def now(self) -> datetime:
        """The current time in the user's own time zone."""
        return datetime.now(self.tz)
