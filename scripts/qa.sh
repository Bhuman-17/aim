#!/usr/bin/env bash
# qa.sh — The QA gate. Run before every pull request. Stops at the first failure.
#   ./scripts/qa.sh            everything
#   ./scripts/qa.sh backend    backend only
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
  step "Backend: tests";              uv run pytest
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
