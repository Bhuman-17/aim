"""
0019_eval_reports.py — Evaluation SLO reports in the database, so Operations shows the latest run
even when the API image was built before it (the image still ships app/reports/slo_latest.json as a
fallback).

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0018

  eval_reports  run (the run's name), finished_at, report (the SLO summary written by
                evaluation/run_evals.py: SLO rows, counts, cost, the 10 worst item ids with short
                reasons; no user data), created_at.

Row-level security is on, like every table: only admins and reviewers (app.roles, set from the
verified sign-in token, migration 0015) can read. The app never writes: evaluation/run_evals.py and
scripts/publish_slo_report.py insert with the owner role (DB_MIGRATION_URL).

ADDITIVE: a new table only; the previous app version keeps working.

Called by: repositories/eval_report_repository.py, scripts/publish_slo_report.py, evaluation/run_evals.py
Tested in: tests/integration/test_eval_reports.py
"""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE eval_reports (
    id           bigserial PRIMARY KEY,
    run          varchar(120) NOT NULL CHECK (length(btrim(run)) > 0),
    finished_at  timestamptz NOT NULL,
    report       jsonb NOT NULL CHECK (jsonb_typeof(report) = 'object'),
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run, finished_at)
);
CREATE INDEX eval_reports_latest_idx ON eval_reports (finished_at DESC, id DESC);

GRANT SELECT ON eval_reports TO pilot_app;

ALTER TABLE eval_reports ENABLE ROW LEVEL SECURITY;

CREATE POLICY eval_reports_staff_read ON eval_reports FOR SELECT
    USING (app_is_admin() OR app_is_reviewer());
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS eval_reports;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
