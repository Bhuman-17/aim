"""
seed_showcase.py — Fills YOUR OWN development account with the showcase content (the demo's three goals
with plans, calendar events and memory facts), so every tab has something real to show in screenshots
and walkthroughs. DEVELOPMENT ONLY.

Called by: a person, by hand:  cd backend && uv run python scripts/seed_showcase.py --email you@example.com
Calls:     core/config.py, db/session.py, services/demo_service.py (the same content as the demo account)
Tested in: tests/unit/test_seed_showcase.py (the safety checks)

Safe by design:
  * refuses any APP_ENV other than development, with no flag to override it;
  * looks up the account by email with the migration (owner) connection, read only, for that one query;
    everything it writes is written as the app role with row-level security on, as that user;
  * it always needs --replace-my-data: the showcase REPLACES that account's own goals (with their
    steps and sessions), calendar events, memory facts and chats (services/demo_service.py reset);
  * prints only the database host and counts, never a URL, password or the email address.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.user_context import UserContext  # noqa: E402
from app.db.session import add_connect_retry, open_session, set_current_user  # noqa: E402
from app.jobs.demo_reset import DEMO_TIMEZONE  # noqa: E402
from app.services import demo_service  # noqa: E402


def refusal(app_env: str) -> str | None:
    """Why the script must not run here, or None when it may."""
    if app_env != "development":
        return f"APP_ENV={app_env}: the showcase is for development databases only."
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Fill your own development account with the showcase.")
    parser.add_argument("--email", required=True, help="the email of the account (signed in at least once)")
    parser.add_argument(
        "--replace-my-data",
        action="store_true",
        help="required: replaces the account's own goals, events, memory facts and chats",
    )
    args = parser.parse_args()
    settings = get_settings()
    host = urlsplit(settings.db_url).hostname
    reason = refusal(settings.app_env)
    if reason:
        print(reason)
        return 2
    if not args.replace_my_data:
        print(
            f"This replaces that account's own goals, calendar events, memory facts and chats on {host} "
            "with the showcase. Re-run with --replace-my-data if that is what you want."
        )
        return 2

    owner = create_engine(settings.db_migration_url)
    add_connect_retry(owner)
    try:
        with owner.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            user_id = conn.execute(
                text("SELECT id FROM users WHERE lower(email) = lower(:email)"), {"email": args.email.strip()}
            ).scalar_one_or_none()
    finally:
        owner.dispose()
    if user_id is None:
        print("No account with that email on this database. Sign in to the app once, then run this again.")
        return 1

    with open_session() as db:
        set_current_user(db, user_id)
        seeded = demo_service.reset(UserContext(db=db, user_id=user_id, timezone=DEMO_TIMEZONE))
    print(
        f"Showcase ready on {host}: {seeded.goals} goals, {seeded.steps} steps, {seeded.sessions} sessions, "
        f"{seeded.events} events, {seeded.facts} memory facts."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
