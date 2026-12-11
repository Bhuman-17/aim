"""
publish_slo_report.py — Copies an SLO report file into the `eval_reports` table (migration 0019), so
Operations shows it without a new API image.

Called by: a person, by hand:
    cd backend && uv run python scripts/publish_slo_report.py                 # app/reports/slo_latest.json
    cd backend && uv run python scripts/publish_slo_report.py path/to/report.json
Calls:     repositories/eval_report_repository.py, db/session.py (connect retry, DB_FORCE_IPV4)
Tested in: tests/integration/test_eval_reports.py (the repository it calls)

Uses DB_MIGRATION_URL (the owner role: the app role can only read the table). Prints the database
host and the run name only, never the URL. Publishing the same run twice replaces it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import add_connect_retry  # noqa: E402
from app.repositories import eval_report_repository  # noqa: E402
from app.services.admin_service import REPORT_FILE  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Store an SLO report in the eval_reports table.")
    parser.add_argument("report", nargs="?", default=str(REPORT_FILE))
    args = parser.parse_args()
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    url = get_settings().db_migration_url.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    add_connect_retry(engine)
    with Session(engine) as db, db.begin():
        eval_report_repository.add(db, report)
    engine.dispose()
    print(f"Published SLO report {report.get('run')!r} to {urlsplit(url).hostname}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
