# app/core/

App-wide basics: `config.py` (every env var, typed), `logging.py`, `security.py` (Auth0 token check), `errors.py` (AIm errors -> HTTP), `user_context.py` (who is asking + their DB session), `disclaimers.py` (texts from `docs/DISCLAIMERS.md`, kept identical by a test), `rate_limit.py` (also `KeyedRateLimiter`, one limit per IP), `demo.py` (read-only demo tokens: HS256 with DEMO_TOKEN_SECRET, own key id and audience, never accepted as an Auth0 sign-in), `abuse_guard.py` (per-IP rate limits with a friendly 429 + Retry-After and a body size limit with a friendly 413; the IP is the proxy's own X-Forwarded-For entry, `TRUSTED_PROXY_HOPS`). Nothing here knows about goals or calendars.

`security_headers.py`: plain ASGI middleware adding nosniff / frame / referrer / no-store / CSP headers (HSTS in production) without buffering streamed answers. `config.Settings.production_problems()`: what stops the app from starting with APP_ENV=production (see docs/DEPLOY.md).

`usage_limit.py`: the cost guard. Daily limits on paid model calls per user (`AI_CALLS_PER_USER_PER_DAY`) and for the whole app (`AI_CALLS_PER_DAY`), counted in this process's memory and reset at midnight in `DEFAULT_TIMEZONE`. A used-up limit raises `UsageLimitError` (429, `limit_reached`, a friendly message).

`error_reporting.py`: Sentry, only when `SENTRY_DSN` is set. sentry-sdk 3 collects bodies, local variables, AI inputs and user identity by default; every one is switched off, and `scrub_event` / `scrub_breadcrumb` keep only method + path, the exception type and the stack trace (messages are replaced: they can quote a goal).
- `network.py`: NET_FORCE_IPV4 (off by default): name lookups return IPv4 addresses only, for local networks with broken IPv6, where every outbound HTTPS call otherwise waits ~40 s.
