# Deploy checklist (first time)

A step-by-step guide to put AIm online with **Neon** (database), **Auth0** (sign-in), **Render** (API)
and **Vercel** (web app). Do the steps in this order; each one says exactly which field to fill.
`docs/DEPLOY.md` explains the why; this page is the how.

Values in `<angle brackets>` are yours to fill in. **Never paste a real password or key into a file
in this repo**; they go only into the dashboards (and, for the migration, into one terminal command).

You will collect these as you go (keep them in a password manager):

| Name | Where it comes from |
| --- | --- |
| `OWNER_URL` | Neon, step 1.4 (the owner connection string, direct host) |
| `APP_URL` | Neon, step 1.6 (the `pilot_app` connection string, direct host) |
| `AUTH0_DOMAIN` | Auth0, step 2.2 |
| `API_AUDIENCE` | Auth0, step 2.1 (the API identifier you choose) |
| `CLIENT_ID` | Auth0, step 2.2 |
| `NAMESPACE` | Auth0, step 2.3 (AIm uses its API identifier, `https://api.aim-app`) |
| `REDIS_URL` | Upstash, step 2a (optional) |
| `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | Cloudflare R2, step 2b (optional) |
| `RENDER_URL` | Render, step 3.2, e.g. `https://aim-api.onrender.com` |
| `VERCEL_URL` | Vercel, step 4.4, e.g. `https://aim.vercel.app` |

---

## 1. Neon (database)

1. Sign in at console.neon.tech → **New Project**.
   - **Project name:** `aim-prod` (keep it separate from `aim-dev`).
   - **Postgres version:** the default (17 or newer).
   - **Region:** the one closest to your Render region (for India: *AWS Asia Pacific (Singapore)*).
2. **pgvector** is available on every Neon plan. You don't switch it on by hand: migration `0004`
   runs `CREATE EXTENSION IF NOT EXISTS vector` as the owner role in step 1.7.
3. Open **SQL Editor** (database `neondb`, the default) and create the app's role. Use a long random
   password (32+ characters, letters and digits; Neon refuses weak ones):
   ```sql
   CREATE ROLE pilot_app LOGIN PASSWORD '<a new long random password>';
   ```
   `pilot_app` never owns a table, so row-level security always applies to it. Migration `0001`
   grants it exactly what it needs.
4. **Dashboard → Connect.** Choose branch `main`, database `neondb`, role = the owner (`neondb_owner`).
   **Turn "Connection pooling" OFF.** The host must NOT contain `-pooler`. AIm needs a direct
   connection: chat memory sets the user once per connection, and the pooler would mix users.
   Copy the string, then change its start from `postgresql://` to `postgresql+psycopg://`.
   That is `OWNER_URL`. It ends with `?sslmode=require` (keep that, and `&channel_binding=require` if present).
5. Check: the host looks like `ep-<words>-<id>.<region>.aws.neon.tech`, with no `-pooler`.
6. Build `APP_URL`: the same string as `OWNER_URL`, with the user and password replaced by
   `pilot_app` and its password: `postgresql+psycopg://pilot_app:<password>@<same host>/neondb?sslmode=require`.
7. **Run the migrations from your laptop.** The variable set in front of the command applies to
   this one command only, so your `.env` (which points at `aim-dev`) stays as it is:
   ```bash
   cd backend
   DB_MIGRATION_URL='<OWNER_URL>' uv run alembic upgrade head
   DB_MIGRATION_URL='<OWNER_URL>' uv run alembic current      # must print the newest version, "(head)"
   ```
   On Windows PowerShell instead: `$env:DB_MIGRATION_URL='<OWNER_URL>'; uv run alembic upgrade head;
   Remove-Item Env:DB_MIGRATION_URL`.
   Always migrate BEFORE deploying a new API version. Since `0010` every request signs in through
   `app_sign_in`, so an API newer than its database fails every request.
8. Check in the SQL Editor: `SELECT extname FROM pg_extension;` lists `vector`.

## 2. Auth0 (sign-in)

1. **Applications → APIs → + Create API**
   - **Name:** `AIm API`
   - **Identifier:** `https://api.aim-app` (URL-shaped, never called; it can't be changed later).
     This is `API_AUDIENCE`, character for character, with no trailing slash.
   - **JWT Profile:** Auth0. **Signing Algorithm:** `RS256`.
   - Then open the API → **Settings** → **Allow Offline Access: ON** (needed for refresh tokens) → **Save**.
2. **Applications → Applications → + Create Application**
   - **Name:** `AIm Web`. **Type:** *Single Page Web Applications* → **Create**.
   - Tab **Settings**: copy **Domain** (`AUTH0_DOMAIN`, e.g. `aim.eu.auth0.com`, without `https://`)
     and **Client ID** (`CLIENT_ID`). The Client Secret is not used.
   - For now set **Allowed Callback URLs**, **Allowed Logout URLs** and **Allowed Web Origins** to
     `http://localhost:5173`. The Vercel URL is added in step 5.
   - Same page, section **Refresh Token Rotation**: **Allow Refresh Token Rotation: ON** → **Save**.
     (iPhone Safari blocks Auth0's hidden iframe, so AIm keeps sessions with rotating refresh tokens.)
3. **Put the email and AIm's roles in the access token** (team invites match on the email).
   The tenant may be shared with other apps (here: FinDoc), so this Action runs for AIm's client only
   and uses AIm's own namespace, `https://api.aim-app` (= `NAMESPACE` = `AUTH0_ROLE_NAMESPACE`).
   - **User Management → Roles → + Create Role**, three times: `admin-aim`, `reviewer-aim`,
     `user-aim`. Give every AIm user `user-aim` (**Users → the user → Roles → Assign Roles**).
     AIm doesn't read roles yet (`ADMIN_ROLES` is unused); they are in the token for later.
   - **Actions → Library → Create Action → Build from scratch**. Name `AIm: add email and roles`,
     **Trigger:** *Login / Post Login* → **Create**, then replace the code with (put your
     `CLIENT_ID` from step 2.2 on the first line):
   ```js
   exports.onExecutePostLogin = async (event, api) => {
     if (event.client?.client_id !== "<CLIENT_ID>") return; // AIm only; other apps are untouched

     const ns = "https://api.aim-app"; // NAMESPACE: the same value as AUTH0_ROLE_NAMESPACE
     const AIM_ROLES = ["admin-aim", "reviewer-aim", "user-aim"];

     if (event.user.email) {
       api.accessToken.setCustomClaim(`${ns}/email`, event.user.email);
       // AIm keeps an email only when this is exactly true.
       api.accessToken.setCustomClaim(`${ns}/email_verified`, event.user.email_verified === true);
     }
     if (event.user.name) {
       api.accessToken.setCustomClaim(`${ns}/name`, event.user.name);
     }
     const roles = (event.authorization?.roles ?? []).filter((role) => AIM_ROLES.includes(role));
     api.accessToken.setCustomClaim(`${ns}/roles`, roles);
   };
   ```
   **Deploy** → **Actions → Triggers → post-login** → drag the action into the flow (order next to
   other apps' Actions doesn't matter) → **Apply**.
   - AIm saves an email only when the token says `email_verified: true`: leave the database
     connection's email verification on. A user who signs in before verifying has no email in AIm
     (team invites to them can't be accepted yet); their next sign-in after verifying fills it in
     (migration `0010`). If another AIm user already has that address, it is not copied: the API
     logs a warning with the user id. A user's verified email change in Auth0 reaches AIm the same way.
   - Do this BEFORE anyone signs in, so the email is there from the start.
   - Check: after a test sign-in the access token (decode it at jwt.io, never paste a production
     token anywhere public) carries `https://api.aim-app/email`, `/email_verified: true`, `/name` and
     `/roles: ["user-aim"]`, with `aud` including `https://api.aim-app`.

## 2a. Upstash (Redis), optional

Shares the daily AI limits across restarts and caches web searches. Skip it and the app keeps all of
that in memory, as before.

1. console.upstash.com → sign in → **Redis → Create Database**.
2. Fill in: **Name** `aim`; **Primary Region** *AWS ap-southeast-1 (Singapore)*, next to Neon and
   Render; no read regions; plan **Free**. Create it.
3. On the database page, under **Connect**, copy the URL that starts with **`rediss://`** (two s's:
   TLS). That is `REDIS_URL`. It contains the password: keep it only in Render and your password
   manager.
4. If you also use Redis on your laptop, give dev its own Upstash database or a different
   `REDIS_KEY_PREFIX` (e.g. `aim-dev:`), so dev doesn't use up production's daily limits.

## 2b. Cloudflare R2 (file storage), optional

Keeps each uploaded PDF so a `[p. N]` citation can open it. Skip it and uploads work as before, without
the file.

1. dash.cloudflare.com → **R2 Object Storage** (the first time, Cloudflare asks you to enable R2; the
   free allowance is enough, but a payment method may be required).
2. **Create bucket** → **Name** `aim-uploads` → **Location** *Automatic* (or *Asia-Pacific* as a hint)
   → **Default storage class** *Standard* → **Create bucket**.
3. Keep it **private**: in the bucket's **Settings**, leave **Public access** off (no *r2.dev* URL,
   no custom domain). AIm only hands out 5-minute signed links. No CORS rule is needed.
4. Back on the R2 overview → **Manage API tokens** (or *API → Manage API tokens*) → **Create API
   token**:
   - **Token name** `aim-api`; **Permissions** *Object Read & Write* (not Admin);
   - **Specify bucket(s):** *Apply to specific buckets only* → `aim-uploads`;
   - **TTL** *Forever* (or set a reminder to rotate it) → **Create API Token**.
5. Copy, now (Cloudflare shows the secret only once): **Access Key ID** = `R2_ACCESS_KEY_ID`, **Secret
   Access Key** = `R2_SECRET_ACCESS_KEY`, and the **S3 endpoint**
   `https://<account id>.r2.cloudflarestorage.com` = `R2_ENDPOINT_URL` (without `/aim-uploads` at the
   end). `R2_BUCKET_NAME` is `aim-uploads`.
6. Before the first upload in production, run migration `0009` on the production database (step 1's
   `alembic upgrade head` already does, if you deploy this version).

## 3. Render (API)

1. dashboard.render.com → **+ New → Web Service** → connect GitHub → pick the `aim` repository.
2. Fill in:
   - **Name:** `aim-api` (this makes `RENDER_URL` = `https://aim-api.onrender.com`; Render shows the
     exact URL at the top of the service page).
   - **Language:** `Docker`. **Branch:** `main`. **Region:** the one closest to Neon (*Singapore*).
   - **Root Directory:** `backend`. **Dockerfile Path:** `./Dockerfile`.
   - **Instance Type:** `Free` (see `docs/DEPLOY.md` for what that means: sleeps after 15 minutes,
     no SMTP).
3. **Environment Variables** (Add from .env is NOT advised: type each one):

   | Key | Value |
   | --- | --- |
   | `APP_ENV` | `production` |
   | `PORT` | `8000` (the port the Dockerfile listens on) |
   | `LOG_LEVEL` | `INFO` |
   | `FRONTEND_URL` | `https://<your Vercel project name>.vercel.app` for now; corrected in step 5 |
   | `AUTH_MODE` | `auth0` |
   | `AUTH0_DOMAIN` | `AUTH0_DOMAIN` |
   | `API_AUDIENCE` | `API_AUDIENCE` |
   | `ALGORITHMS` | `["RS256"]` |
   | `AUTH0_ROLE_NAMESPACE` | `NAMESPACE` |
   | `DB_URL` | `APP_URL` (the `pilot_app` one, never the owner) |
   | `OPENAI_API_KEY` | your key |
   | `BOOTSTRAP_DEMO_DATA` | `false` |
   | `AI_CALLS_PER_USER_PER_DAY` / `AI_CALLS_PER_DAY` | `150` / `1500` (or lower) |
   | `REDIS_URL` (optional) | the `rediss://` URL from step 2a |
   | `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME` (optional, all four) | step 2b; bucket `aim-uploads` |
   | optional | `TAVILY_API_KEY`, `EXA_API_KEY`, `LANGFUSE_*`, `SENTRY_DSN`, email settings (`docs/DEPLOY.md`) |

   Do NOT add `DB_MIGRATION_URL`: the owner password stays on your laptop.
4. **Advanced → Health Check Path:** `/api/v1/health/ready` → **Deploy Web Service**.
5. Wait for "Live". If the log says *Not safe for production*, it lists the setting names to fix.
6. Check: open `<RENDER_URL>/api/v1/health/ready` → `{"status":"ok","database":"ok"}`.
7. In OpenAI's dashboard (**Settings → Limits**), set a monthly budget for the project the key
   belongs to. That is the hard spending cap.

## 4. Vercel (web app)

1. vercel.com → **Add New… → Project** → import the `aim` repository.
2. **Root Directory:** `frontend` (click *Edit*). **Framework Preset:** Vite (detected).
   **Build Command:** `npm run build`. **Output Directory:** `dist`. `frontend/vercel.json` already
   makes links like `/teams/<id>` work.
3. **Environment Variables** (all are visible in the browser, so no secrets):

   | Key | Value |
   | --- | --- |
   | `VITE_API_URL` | `<RENDER_URL>/api/v1` |
   | `VITE_AUTH_MODE` | `auth0` (must be set: without it nobody can sign in) |
   | `VITE_AUTH0_DOMAIN` | `AUTH0_DOMAIN` |
   | `VITE_AUTH0_CLIENT_ID` | `CLIENT_ID` |
   | `VITE_AUTH0_AUDIENCE` | `API_AUDIENCE` |

4. **Deploy.** Your address is under **Settings → Domains** (e.g. `https://aim.vercel.app`): that is
   `VERCEL_URL`.

## 5. Fill the URLs back in

1. **Render → aim-api → Environment:** set `FRONTEND_URL` to exactly `VERCEL_URL` (https, no
   trailing slash). It is the only website allowed to call the API (CORS). **Save** (Render redeploys).
2. **Auth0 → Applications → AIm Web → Settings:** add `VERCEL_URL` to **Allowed Callback URLs**,
   **Allowed Logout URLs** and **Allowed Web Origins** (comma-separated, keep `http://localhost:5173`
   if you still use local sign-in) → **Save**.
3. If you changed `VITE_*` values in Vercel after the first deploy: **Deployments → … → Redeploy**
   (they are built into the page).

## 6. Check it

```bash
./scripts/smoke.sh <RENDER_URL> <VERCEL_URL>
```
It checks: health and readiness, that protected routes refuse requests without a token, the
security headers, CORS for your web app only, `/docs` hidden, and that the web app (and a deep link
like `/teams/x`) loads. Then, in a browser: open `VERCEL_URL`, sign in, accept the consent screen,
and send one chat message.

If a check fails: `docs/DEPLOY.md` § "Check it" lists the usual causes (CORS errors mean
`FRONTEND_URL` doesn't exactly match the web app's address).
