# app/reports/

`slo_latest.json`: the SLO table from the latest full evaluation run (written by
`evaluation/run_evals.py`; read by `services/admin_service.py` for `GET /api/v1/admin/slo-report`,
admins only). It holds the SLO rows, the 10 worst item ids with reasons, the run's cost and commit:
no user data. It is committed so the API image ships the report of the code it runs.
