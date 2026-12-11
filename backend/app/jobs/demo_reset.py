"""
demo_reset.py — The nightly reset of the shared demo account ("Explore a demo").

Called by: jobs/reminders.py (start_scheduler adds it at 03:30 in the demo's time zone when DEMO_ENABLED)
Calls:     db/session.py, repositories/goal_repository.py, services/demo_service.py, core/demo.py
Tested in: tests/integration/test_demo_seed.py

It only RESETS: if the demo account has no goals (nobody has run scripts/seed_demo.py on this
database yet), it changes nothing, so turning DEMO_ENABLED on never writes demo data by itself.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from app.core.demo import DEMO_NAME, DEMO_SUB
from app.core.user_context import UserContext
from app.db.session import get_or_create_user_id, open_session, set_current_user
from app.repositories import goal_repository
from app.services import demo_service

log = logging.getLogger(__name__)
JOB_ID = "aim-demo-reset"
RESET_HOUR = 3
RESET_MINUTE = 30
DEMO_TIMEZONE = "Asia/Kolkata"


def reset_if_seeded(session: Callable = open_session) -> bool:
    """True when the demo was reset; False when there is no demo account on this database."""
    try:
        with session() as db:
            user_id = get_or_create_user_id(db, DEMO_SUB, None, DEMO_NAME)
            set_current_user(db, user_id)
            if not goal_repository.list_goals(db, include_archived=True):
                return False  # never seeded here: leave it empty
            demo_service.reset(UserContext(db=db, user_id=user_id, timezone=DEMO_TIMEZONE))
            return True
    except Exception:  # a failed reset must not stop the reminder job
        log.exception("The nightly demo reset failed.")
        return False
