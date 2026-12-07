#!/usr/bin/env bash
# qa.sh — The QA gate. Run before every pull request. Stops at the first failure.
#   ./scripts/qa.sh            everything
#   ./scripts/qa.sh backend    backend only
#   ./scripts/qa.sh frontend   frontend only
# Database tests (tests/integration, incl. teammate privacy) run whenever a database is configured:
# DB_URL in .env (they use DB_MIGRATION_URL, the owner role) or TEST_DB_OWNER_URL (e.g. a throwaway
# Postgres). Each test is one rolled-back transaction and the run fails if test data is left behind.
# No database, or a database behind this code's newest migration -> a loud SKIPPED banner with the
# reason; QA_REQUIRE_DB=1 turns that into a failure. The tests never run migrations themselves.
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
  if grep -qE "DB_TESTS_SKIPPED|MIGRATION_PENDING" "$db_log"; then
    skipped="$(grep -Eo 'SKIPPED \[[0-9]+\]' "$db_log" | grep -Eo '[0-9]+' | awk '{s+=$1} END {print s+0}')"
    reason="$(grep -Eo '(DB_TESTS_SKIPPED|MIGRATION_PENDING): .*' "$db_log" | head -1 | tr -d '\r')"
    bar="!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
    printf '\n%s\n' "$bar"
    printf '%s\n' "!!  DATABASE TESTS SKIPPED (${skipped}): row-level security, teammate privacy,"
    printf '%s\n' "!!  invites, RAG and insights were NOT checked."
    printf '%s\n' "!!  ${reason}"
    printf '%s\n\n' "$bar"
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
