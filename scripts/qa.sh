#!/usr/bin/env bash
# qa.sh — The QA gate. Run before every pull request. Stops at the first failure.
#   ./scripts/qa.sh            everything
#   ./scripts/qa.sh backend    backend only
#   ./scripts/qa.sh frontend   frontend only
# Database tests (tests/integration, incl. teammate privacy) run whenever a database is configured:
# DB_URL in .env (they use DB_MIGRATION_URL, the owner role) or TEST_DB_OWNER_URL (e.g. a throwaway
# Postgres). Each test is one rolled-back transaction and the run fails if test data is left behind.
# No database -> a loud SKIPPED banner; QA_REQUIRE_DB=1 turns that into a failure.
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n== %s ==\n' "$1"; }
part="${1:-all}"

if [[ "$part" == "all" || "$part" == "backend" ]]; then
  pushd backend >/dev/null
  step "Backend: lint (ruff)";        uv run ruff check app tests
  step "Backend: format check";       uv run ruff format --check app tests
  step "Backend: types (mypy)";       uv run mypy app
  step "Backend: compile";            uv run python -m compileall -q app
  step "Backend: unit tests";         uv run pytest --ignore=tests/integration
  step "Backend: database tests"
  db_log="$(mktemp)"
  uv run pytest tests/integration -rs | tee "$db_log"
  if grep -q "DB_TESTS_SKIPPED" "$db_log"; then
    skipped="$(grep -Eo 'SKIPPED \[[0-9]+\]' "$db_log" | grep -Eo '[0-9]+' | awk '{s+=$1} END {print s+0}')"
    printf '
%s
' "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
    printf '%s
'   "!!  DATABASE TESTS SKIPPED (${skipped}): row-level security, teammate privacy,"
    printf '%s
'   "!!  invites, RAG and insights were NOT checked. Set DB_URL in .env (or"
    printf '%s
'   "!!  TEST_DB_OWNER_URL) to run them.                                      "
    printf '%s

' "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
    rm -f "$db_log"
    if [[ "${QA_REQUIRE_DB:-0}" == "1" ]]; then echo "QA_REQUIRE_DB=1: failing because the database tests were skipped"; exit 1; fi
  else
    echo "Database tests ran: $(grep -Eo '[0-9]+ passed' "$db_log" | tail -1)"
    rm -f "$db_log"
  fi
  popd >/dev/null
fi

if [[ "$part" == "all" || "$part" == "frontend" ]]; then
  pushd frontend >/dev/null
  step "Frontend: lint";              npm run lint
  step "Frontend: tests";             npm run test -- --run
  step "Frontend: build";             npm run build
  step "Frontend: e2e types";         npx tsc --noEmit -p e2e/tsconfig.json
  step "Frontend: e2e (Playwright)";  npm run e2e   # Chromium 1280 px + WebKit iPhone, fake API, no model
  popd >/dev/null
fi

if [[ "$part" == "all" ]]; then
  step "Secret scan (gitleaks)"
  if command -v gitleaks >/dev/null; then gitleaks detect --no-banner --redact; else echo "gitleaks not installed: SKIPPED (install it before pushing)"; fi
fi

printf '\nQA PASSED\n'
