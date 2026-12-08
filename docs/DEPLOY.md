# Deploying AIm

How to run AIm for real users: the settings it needs, migrations, starting it, checking it and
rolling back. This is written for the planned setup (API on Render from `backend/Dockerfile`,
web app on Vercel, Postgres on Neon), but every step is plain Postgres + a container + static files.

**First deploy? Follow `docs/DEPLOY_CHECKLIST.md`** (click-by-click, in order), then run
`./scripts/smoke.sh <api-url> <frontend-url>`.

> Nothing here has been deployed yet. The production checks run in the unit tests
> (`tests/unit/api/test_app_security.py`). The Docker image has not been built on the dev machine,
> because Docker isn't installed there.

---

## 1. Settings

There is **one** list of names: the root `.env.example`. A unit test
(`tests/unit/core/test_production_config.py`) fails if a backend setting is missing from it, or if
any secret in it has a value. In production, set the values in the host's dashboard, not in a file.

### API (Render): required in production

| Name | Value in production | Why |
| --- | --- | --- |
| `APP_ENV` | `production` | Turns on the production checks below, HSTS, and turns off `/docs` |
| `LOG_LEVEL` | `INFO` (never `DEBUG`) | Debug logs can contain personal data |
| `FRONTEND_URL` | `https://<your web app>` | The **only** CORS origin, and the link in invite emails |
| `AUTH_MODE` | `auth0` | The local sign-in is refused in production |
| `AUTH0_DOMAIN`, `API_AUDIENCE` | from Auth0 | Token checks |
| `ALGORITHMS`, `ADMIN_ROLES` | `["RS256"]`, as in Auth0 | Token checks / roles |
| `AUTH0_ROLE_NAMESPACE` | `https://api.aim-app` (AIm's own, not another app's) | Namespace of the custom claims the Auth0 Action adds (`<namespace>/email`, `/email_verified`, `/name`). Without them users have no email, and **team invites can't be accepted** |
| `DB_URL` | `postgresql+psycopg://pilot_app:…@<prod host>/…` | **App role** (row-level security applies) |
| `DB_MIGRATION_URL` | `postgresql+psycopg://<owner>:…@<prod host>/…` | Owner role, for migrations **only** |
| `OPENAI_API_KEY` | key | All agents and embeddings |
| `BOOTSTRAP_DEMO_DATA` | `false` | |

### API: optional

**Cost guard** (dev and production share one OpenAI key): `AI_CALLS_PER_USER_PER_DAY` (default
`150`) and `AI_CALLS_PER_DAY` (default `1500`) cap paid model calls per user and for everyone, per
day. One call is one chat-model answer or one embeddings request (a PDF is one per ~96 chunks); the
moderation check is free and not counted. When a limit is used up, the chat answers with a calm
message, and upload and the Progress "Ask" box show a calm notice (HTTP 429 `limit_reached`).
Plans, calendar and progress keep working. `0` switches a limit off, which production refuses.
With `REDIS_URL` set (below) the counts live in Redis: they survive restarts and deploys and every
API process shares them. Without it (or while Redis is down) they live in the API's memory and reset
on every restart. Either way they reset at midnight (`DEFAULT_TIMEZONE`), and dev and production count
separately as long as they use different Redis databases or `REDIS_KEY_PREFIX`es. **Also set a monthly budget limit on the OpenAI
project** (OpenAI dashboard → Settings → Limits); that is the hard cap, the app's guard only stops
runaways.

**Redis (Upstash), optional:** `REDIS_URL` (the `rediss://` URL from Upstash; production refuses a
plain `redis://` one), `REDIS_KEY_PREFIX` (default `aim:`), `REDIS_ENABLED` (default `true`; `false`
switches Redis off without deleting the URL). With it: the daily AI limits above and the per-minute
web-search limits are shared and survive restarts, and Tavily/Exa results are cached for 24 hours (a
repeated question costs no search). Without it, all of that stays in memory exactly as before. If Redis
goes down, the API logs one warning, carries on in memory, and tries Redis again 30 s later: users never
see an error from it. Only counters and search results are stored there, never notes or personal data
(the cache key is a hash of the question).

**File storage (Cloudflare R2), optional:** `R2_ENDPOINT_URL` (`https://<account id>.r2.cloudflarestorage.com`,
without the bucket name), `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME` (`aim-uploads`);
all four or none (production refuses a half-set one); `R2_ENABLED` (default `true`) switches it off.
With it, every uploaded PDF is also kept privately at `users/<user id>/documents/<document id>.pdf`, and
a `[p. N]` citation opens it at page N through a 5-minute signed link that only the document's owner can
get (`GET /api/v1/documents/{id}/file`). Deleting a document deletes its file; "Delete my account"
deletes the user's whole folder. If R2 fails during an upload, the notes are still saved and the user
sees a short note; documents uploaded before (or without R2) keep working but can't be opened. The
bucket stays private and needs no CORS rule (links open in a new tab). Migration `0009` adds the
`documents.file_key` column it uses.

`TAVILY_API_KEY` / `EXA_API_KEY` (web sources for plans; without them plans cite fewer URLs),
`LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_BASE_URL` (tracing), `SENTRY_DSN`
(errors; no personal data is sent), `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` /
`APPLICATION_EMAIL` (team invites; without them the app shows a copy-link instead). Render's free plan
blocks outgoing SMTP, so there set `EMAIL_PROVIDER` to `resend`, `postmark` or `brevo` and
`EMAIL_API_KEY` to that service's API key (Postmark: the *Server API token*), plus `APPLICATION_EMAIL`
(a sender address the service has verified) and optionally `SUPPORT_EMAIL` (reply-to). No account is
chosen for you: any one of the three works, the SMTP settings are then ignored, and the copy-link
fallback stays when sending fails,
model names and rate limits (defaults are fine).

**The API refuses to start** in production while any of these is wrong. The error lists the setting
names, never their values (`Settings.production_problems()`):
local sign-in, missing Auth0 settings, `FRONTEND_URL` not `https://` or pointing at localhost or using
`*`, `DB_URL` on localhost or using the same role as `DB_MIGRATION_URL`, no OpenAI key, `DEBUG` logs,
demo data, a cost-guard limit set to `0`, a `REDIS_URL` that isn't `rediss://`, R2 settings only
partly filled in.

### Web app (Vercel): build-time values

`VITE_API_URL=https://<api host>/api/v1`, `VITE_AUTH_MODE=auth0`, `VITE_AUTH0_DOMAIN`,
`VITE_AUTH0_CLIENT_ID`, `VITE_AUTH0_AUDIENCE`. These end up **inside the JavaScript bundle**, so
never put a secret in a `VITE_*` value.
**Set `VITE_AUTH_MODE=auth0` explicitly.** When it's missing, the build defaults to local sign-in,
and the production API refuses that, so nobody could sign in.

### What is already safe by default

- **CORS:** only `FRONTEND_URL`, no credentials (sign-in uses a Bearer token), and only the
  methods and headers the web app uses.
- **Cookies:** the API sets none. The Auth0 SPA SDK keeps its tokens in the browser.
- **Headers on every answer:** `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
  `Cache-Control: no-store`, a CSP that allows nothing (it's a JSON API), and HSTS in production.
- **Errors:** an unexpected error returns `{"code": "internal", "message": "Something went
  wrong."}`. Tracebacks stay in the server log.
- **Docs:** `/docs`, `/redoc` and `/openapi.json` exist only outside production.
- **Database:** the app connects as `pilot_app`, which never owns tables, so row-level security
  always applies. Connections are checked before use and replaced every 4 minutes, because Neon
  closes idle ones.

---

## 2. Database and migrations

Migrations are plain SQL in `backend/alembic/versions/` and run as the **owner** role
(`DB_MIGRATION_URL`). The app never runs them by itself.

```bash
cd backend
uv run alembic current            # which version the database is on
uv run alembic history            # what exists
uv run alembic upgrade head       # apply what is missing
```

**Before every migration in production:**
1. Make a restore point. On Neon, create a branch from production ("backup-YYYY-MM-DD"), or use
   point-in-time restore; on other hosts, use `pg_dump`.
2. Read the new migration. Migrations from `0006` on should be **additive** (new tables, columns,
   functions or policies; no drops or renames in the same release), so the previous app version
   still works against the new schema. That is what makes an app-only rollback safe.
3. Run it **before** starting the new app version (the new code may need it).

First setup of an empty database: create the `pilot_app` role (`docs/SETUP.md`), then
`uv run alembic upgrade head`. Migration `0001` grants `pilot_app` exactly what it needs.

---

## 3. Start the app

**API (container):** `backend/Dockerfile` installs exactly the versions in `backend/uv.lock`
(`uv sync --frozen --no-dev`; after changing `pyproject.toml`, run `uv lock` and commit `uv.lock`, or
the build stops) and runs `uvicorn app.main:app --host 0.0.0.0 --port 8000` (no `--reload`).
- On Render, set the health check path to `/api/v1/health/ready`.
- If the host assigns a port through `$PORT`, change the command to use it. Render can also be set
  to forward to port 8000.

Without Docker:

```bash
cd backend
uv sync --no-dev
uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers
```

**Web app:** `cd frontend && npm ci && npm run build`, then serve `frontend/dist/` as static files.
Every unknown path must fall back to `index.html`, because routes like `/teams/<id>` and
`/join/<token>` live in the browser. On Vercel, `frontend/vercel.json` does that: every path is
rewritten to `/index.html`, but a real file (the JS, CSS and images in `dist/`) is always served first.
Set the Vercel project's root folder to `frontend` (build `npm run build`, output `dist`).

**Cold starts (Render free):** the API sleeps after 15 quiet minutes and takes about a minute to
wake. The web app handles it (`frontend/src/api/wake.ts`): a request that hangs, fails to connect or
gets a 502/503/504 from Render's proxy makes it check `GET /api/v1/health`. If that doesn't answer,
it shows "Waking up the server…", polls with backoff for up to about 90 seconds, then sends the
request again. A change (POST/PATCH/DELETE) is re-sent only if the server was really down, so
nothing is sent twice.

**Memory (Render free has 512 MB):** the API uses about 150 MB. The worst upload the app accepts
(15 MB, 300 pages of dense text, ~17,000 chunks) adds about 180 MB, because embeddings are fetched
in groups and kept as 4-byte floats (`backend/tests/perf/README.md`).

### Check it

`./scripts/smoke.sh <api-url> <frontend-url>` runs the checks below that need no sign-in.

| Check | Expect |
| --- | --- |
| `GET /api/v1/health` | `200 {"status":"ok"}`: the process answers (no database needed) |
| `GET /api/v1/health/ready` | `200 {"status":"ok","database":"ok"}`, or `503` if the database can't be reached |
| `GET /docs` | `404` in production |
| Sign in on the web app | The consent screen first, then Chat |
| Browser console | No CORS errors (if there are any, `FRONTEND_URL` doesn't exactly match the web app's origin) |

---

## 4. Roll back

**App only (the usual case):** redeploy the previous image or commit. On Render, use
"Rollback" on the last good deploy; on Vercel, "Promote" the previous deployment. Because
migrations are additive, the previous version runs fine on the newer schema.

**Database (only if a migration itself is wrong):**
1. Stop or roll back the app first, so nothing writes while you change the schema.
2. If the migration's undo loses no data you need, run `cd backend && uv run alembic downgrade <previous revision>`
   (for example `downgrade 0004` to undo `0005`). Every migration has a downgrade, and
   **each one drops what it created**. Undoing `0005`, for example, deletes all invitations.
   Undoing `0006` only drops its four functions and puts the old `spaces` policy back (no data is
   lost), but then the app version with "Delete team" / "Unshare" gets errors on those buttons.
3. Otherwise, restore the restore point from step 2.1 (on Neon, reset production to the backup
   branch), then redeploy the app version that matches it.
4. Run `uv run alembic current` again and check `/api/v1/health/ready`.

---

## 5. Not done yet (before the first real deploy)

- Build and run `backend/Dockerfile` once (Docker wasn't available on the dev machine). Its install
  step (`uv sync --frozen --no-dev` from `uv.lock`, Python 3.12) was checked without Docker, and the
  app starts on those packages alone; `tests/unit/test_production_dependencies.py` keeps it that way.
  Also consider running the container as a non-root user.
- Set the Vercel project's root folder to `frontend` (the rewrite is in `frontend/vercel.json`), and
  set the Render health check path.
- `scripts/qa.sh` runs the database tests whenever `DB_URL` is set. In CI, point
  `TEST_DB_OWNER_URL` at a **throwaway** database, never at production.
