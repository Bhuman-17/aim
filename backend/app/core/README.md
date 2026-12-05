# app/core/

App-wide basics: `config.py` (every env var, typed), `logging.py`, `security.py` (Auth0 token check), `errors.py` (AIm errors -> HTTP), `user_context.py` (who is asking + their DB session), `disclaimers.py` (texts from `docs/DISCLAIMERS.md`, kept identical by a test), `rate_limit.py`. Nothing here knows about goals or calendars.

`security_headers.py`: plain ASGI middleware adding nosniff / frame / referrer / no-store / CSP headers (HSTS in production) without buffering streamed answers. `config.Settings.production_problems()`: what stops the app from starting with APP_ENV=production (see docs/DEPLOY.md).
