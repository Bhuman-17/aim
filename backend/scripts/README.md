# backend/scripts/

Hand-run maintenance scripts. Not imported by the app, not run by `scripts/qa.sh`.

| Script | What it does |
| --- | --- |
| `test_data_report.py` | **Dry run only.** Lists old test data in the development database (`test|...` users and everything they own, "Smoke test goal", "Smoke class") with row counts, checks that none of it touches the two real goals (Couch-to-5K, GATE CSE) or anything under them, and prints the DELETE statements a clean-up would run, as text. One READ ONLY transaction; there is no code that deletes. Run: `cd backend && uv run python scripts/test_data_report.py` |
| `publish_slo_report.py` | Copies an SLO report (default `app/reports/slo_latest.json`) into the `eval_reports` table, so Operations shows it without a new image. Uses `DB_MIGRATION_URL` (owner role); prints only the host and run name. Run: `cd backend && uv run python scripts/publish_slo_report.py [report.json]`. |
| `seed_demo.py` | Writes (or resets) the shared **read-only demo account** for "Explore a demo": 3 sample goals (GATE, first 5K, Dubai trip) with plans, 3 calendar events and 4 memory facts, laid out around today. Only touches the demo login's own rows, runs as the app role (row-level security on), refuses APP_ENV=production without `--production`, prints only the database host. Run: `cd backend && uv run python scripts/seed_demo.py`. The nightly job (`app/jobs/demo_reset.py`, 03:30 IST, when `DEMO_ENABLED=true`) keeps it fresh once seeded. |
