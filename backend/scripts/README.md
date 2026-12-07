# backend/scripts/

Hand-run maintenance scripts. Not imported by the app, not run by `scripts/qa.sh`.

| Script | What it does |
| --- | --- |
| `test_data_report.py` | **Dry run only.** Lists old test data in the development database (`test|...` users and everything they own, "Smoke test goal", "Smoke class") with row counts, checks that none of it touches the two real goals (Couch-to-5K, GATE CSE) or anything under them, and prints the DELETE statements a clean-up would run, as text. One READ ONLY transaction; there is no code that deletes. Run: `cd backend && uv run python scripts/test_data_report.py` |
