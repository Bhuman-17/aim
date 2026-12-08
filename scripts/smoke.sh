#!/usr/bin/env bash
# smoke.sh — After a deploy: check that the API and the web app answer the way production should.
#
#   ./scripts/smoke.sh <api-url> <frontend-url>
#   ./scripts/smoke.sh https://aim-api.onrender.com https://aim.vercel.app
#
# <api-url> may end in /api/v1 or not. Read-only: no sign-in, no data written, no secrets needed.
# The first request may take up to a minute while a free Render service wakes up.
# Exit code 0 when every check passes, 1 otherwise. One PASS / FAIL line per check.
#
# Called by: a person after deploying (docs/DEPLOY_CHECKLIST.md, step 6)
# Calls:     curl, grep (nothing else)
# Tested in: run by hand against a local API in auth0 mode + the web app (docs/QA_STATUS.md)

set -u

if [ $# -ne 2 ]; then
  echo "Usage: $0 <api-url> <frontend-url>" >&2
  exit 2
fi

API="${1%/}"
API="${API%/api/v1}"
API_V1="$API/api/v1"
WEB="${2%/}"
FAILED=0
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

pass() { echo "PASS  $1"; }
fail() { echo "FAIL  $1"; FAILED=1; }

# status <method> <url> [extra curl args...] -> prints the HTTP status (000 when unreachable).
status() {
  local method="$1" url="$2"
  shift 2
  curl -s -o "$TMP/body" -D "$TMP/headers" -X "$method" --max-time 30 -w '%{http_code}' "$@" "$url" \
    || true
}

expect() { # expect <label> <wanted status> <method> <url> [curl args...]
  local label="$1" want="$2" method="$3" url="$4"
  shift 4
  local got
  got="$(status "$method" "$url" "$@")"
  if [ "$got" = "$want" ]; then pass "$label ($got)"; else fail "$label: wanted $want, got $got"; fi
}

echo "API: $API_V1"
echo "Web: $WEB"
echo

# --- API: wake it up, then health ------------------------------------------------------------------
echo "Waking the API (a free Render service can take up to a minute)..."
for _ in $(seq 1 12); do
  code="$(status GET "$API_V1/health")"
  [ "$code" = "200" ] && break
  sleep 5
done

expect "health answers" 200 GET "$API_V1/health"

code="$(status GET "$API_V1/health/ready")"
if [ "$code" = "200" ] && grep -q '"database":"ok"' "$TMP/body"; then
  pass "ready: database reachable as the app role ($code)"
else
  fail "ready: wanted 200 with \"database\":\"ok\", got $code $(head -c 200 "$TMP/body")"
fi

# --- API: protected routes refuse requests without a token ----------------------------------------
for path in /me /goals /teams /documents /documents/00000000-0000-0000-0000-000000000000/file /progress; do
  expect "no token: GET $path refused" 401 GET "$API_V1$path"
done
expect "no token: POST /chat refused" 401 POST "$API_V1/chat" \
  -H 'Content-Type: application/json' --data '{"message":"hello"}'
expect "bad token: GET /me refused" 401 GET "$API_V1/me" -H 'Authorization: Bearer not-a-real-token'

# --- API: production settings ------------------------------------------------------------------------
expect "API docs hidden in production (/docs)" 404 GET "$API/docs"
expect "API schema hidden in production (/openapi.json)" 404 GET "$API/openapi.json"

status GET "$API_V1/health" >/dev/null
if grep -qi '^x-content-type-options: *nosniff' "$TMP/headers"; then
  pass "security headers present"
else
  fail "security headers missing (x-content-type-options)"
fi
if grep -qi '^strict-transport-security:' "$TMP/headers"; then
  pass "HSTS header present"
else
  fail "HSTS header missing (is APP_ENV=production?)"
fi

# CORS: the web app's origin is allowed, any other origin is not.
status OPTIONS "$API_V1/me" -H "Origin: $WEB" -H 'Access-Control-Request-Method: GET' \
  -H 'Access-Control-Request-Headers: authorization' >/dev/null
if grep -qi "^access-control-allow-origin: *$WEB" "$TMP/headers"; then
  pass "CORS allows the web app ($WEB)"
else
  fail "CORS does not allow $WEB: FRONTEND_URL on the API must be exactly this address"
fi
status OPTIONS "$API_V1/me" -H 'Origin: https://not-aim.example' -H 'Access-Control-Request-Method: GET' \
  >/dev/null
if grep -qi '^access-control-allow-origin:' "$TMP/headers"; then
  fail "CORS allows an unknown website (https://not-aim.example)"
else
  pass "CORS refuses other websites"
fi

# --- Web app -------------------------------------------------------------------------------------------
for path in / /teams/x /join/abc123 /goals; do
  code="$(status GET "$WEB$path")"
  if [ "$code" = "200" ] && grep -q '<div id="root">' "$TMP/body"; then
    pass "web app serves the page at $path ($code)"
  else
    fail "web app at $path: wanted 200 with the app page, got $code"
  fi
done

status GET "$WEB/" >/dev/null
script="$(grep -o '<script[^>]*src="[^"]*"' "$TMP/body" | head -n 1 | sed 's/.*src="\([^"]*\)"/\1/')"
if [ -z "$script" ]; then
  fail "web app page has no script tag"
else
  case "$script" in http*) url="$script" ;; *) url="$WEB$script" ;; esac
  code="$(status GET "$url")"
  if [ "$code" = "200" ] && grep -qi '^content-type: *[a-z/]*javascript' "$TMP/headers"; then
    pass "web app script loads ($script)"
  else
    fail "web app script $script: wanted 200 JavaScript, got $code"
  fi
fi

echo
if [ "$FAILED" -eq 0 ]; then
  echo "All checks passed."
else
  echo "Some checks failed: see docs/DEPLOY.md, section \"Check it\"."
fi
exit "$FAILED"
