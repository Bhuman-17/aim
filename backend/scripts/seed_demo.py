"""
seed_demo.py — Writes (or resets) the shared read-only demo account for "Explore a demo".

Called by: a person, by hand:  cd backend && uv run python scripts/seed_demo.py
Calls:     db/session.py (as the app role, row-level security on), services/demo_service.py
Tested in: tests/integration/test_demo_seed.py (the service it calls)

Safe by design: it only touches the demo user's own rows (the "demo|aim-explorer" login). It refuses
to run when APP_ENV=production unless --production is given, and prints only the database host,
never the URL or password. The nightly job (jobs/demo_reset.py) keeps the demo fresh afterwards.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.demo import DEMO_NAME, DEMO_SUB  # noqa: E402
from app.core.user_context import UserContext  # noqa: E402
from app.db.session import get_or_create_user_id, open_session, set_current_user  # noqa: E402
from app.jobs.demo_reset import DEMO_TIMEZONE  # noqa: E402
from app.services import demo_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Write or reset the AIm demo account.")
    parser.add_argument("--production", action="store_true", help="allow APP_ENV=production")
    args = parser.parse_args()
    settings = get_settings()
    host = urlsplit(settings.db_url).hostname or "?"
    if settings.is_production and not args.production:
        print(f"APP_ENV=production (database host {host}). Re-run with --production if you really mean it.")
        return 2
    with open_session() as db:
        user_id = get_or_create_user_id(db, DEMO_SUB, None, DEMO_NAME)
        set_current_user(db, user_id)
        seeded = demo_service.reset(UserContext(db=db, user_id=user_id, timezone=DEMO_TIMEZONE))
    print(
        f"Demo account ready on {host}: {seeded.goals} goals, {seeded.steps} steps, "
        f"{seeded.sessions} sessions, {seeded.events} events, {seeded.facts} memory facts."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
