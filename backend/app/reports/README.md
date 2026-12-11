# app/reports/

`slo_latest.json`: the SLO table from the latest full evaluation run (written by
`evaluation/run_evals.py`; read by `services/admin_service.py` for `GET /api/v1/admin/slo-report`,
admins only). It holds the SLO rows, the 10 worst item ids with reasons, the run's cost and commit:
no user data. It is committed so the API image ships the report of the code it runs.

Since migration 0019 the runner also stores the report in the `eval_reports` table (and
`scripts/publish_slo_report.py` copies a file there); Operations shows the newest of the two, after
`services/admin_service.normalise()` fills any field an older run left out.
