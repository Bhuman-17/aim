# frontend/

React 18 + Vite + TypeScript + Tailwind + TanStack Query. Auth0 when `VITE_AUTH_MODE=auth0`.

| Folder | What lives there |
| --- | --- |
| `src/pages/` | One file per screen (`<Name>Page.tsx`). Pages arrange components and call hooks. |
| `src/components/` | Reusable pieces, grouped by area: `common/` (ErrorBoundary, ConsentGate, `EmptyState`: the friendly "nothing here yet" panel with one next step, `Animation`/`Celebration`: Lottie plane, runner and confetti, a still frame or nothing under reduced motion), `layout/`, `brand/`, `chat/` (question and plan cards, "Change my answers", past-chat transcript cards), `goals/` (`PlanEditor`: change a booked plan with preview → approve → undo; `AreaPicker`: move a plan to another life area), `plans/` (`ChatList`: Conversations on the Plans page), `plan/` (`PlanTabs`: the plan page's Conversation, Files and Changes tabs; `TripPanel` + lazy `TripMap`: a trip's Day by day weather (Open-Meteo), Leaflet + OpenStreetMap map with numbered day pins and a route, money in local currency with the rate date (Frankfurter)), `today/` (`LifeGlance`: "My life at a glance" + the balance warning with Preview the move), `insights/` (`DeviationChart`: plan vs actual with forecast and "Preview a catch-up"; `InsightsParts`: KPI cards, life balance, Am I on track?, 12-week heatmap, next-30-days deadlines), `common/AreaTag` (the coloured life-area pill), `chat/VoiceButton` ("Talk to AIm", only when voice is on; the SDK loads lazily), `account/` (name form, `AreaNamesSection`: rename life areas), `onboarding/` (`Welcome`: first-run "What's your AIm?" with four example goals and a 3-step tour, once per person, never for someone who already has goals), `calendar/` (FullCalendar week grid, re-plan card, sheets), `notes/` ("Your notes" list; `NoteCitation`: a [p. N] citation that opens your own kept PDF at that page through a 5-minute signed link), later `charts/`, `team/`. |
| `src/assets/lottie/` | The three Lottie animations, made in-repo by `scripts/make_lottie.py` (no third-party art); `CREDITS.md` says so. `lottie-react` loads them lazily. |
| `src/hooks/` | Data hooks (`use<Thing>`): fetch, cache, refresh. Pages never call `fetch` directly. |
| `src/api/` | `apiClient.ts` (the only place that talks HTTP) and one object per backend resource. |
| `src/types/` | TypeScript shapes matching `backend/app/schemas/`. Same field names. |
| `src/auth/` | Sign-in gate; hands the token to `apiClient`. |
| `src/utils/` | Small display helpers (`insights.ts`: the Insights one-line summary, KPI cards, heatmap layout and deadlines, counted from `/progress`), the chat transcript, `lazyWithReload` (a stale tab after a deploy reloads once), and `errorReporting` (Sentry only with `VITE_SENTRY_DSN`, loaded lazily; no typed text, tokens or query strings are sent). Scheduling maths lives in the backend, not here. |

Screens (docs/design/*.dc.html): signed out → `LandingPage`; signed in → `AppLayout` (sidebar with
"New goal or chat", Home, Chat, Goals, Calendar, Progress, Teams, Notes, Operations for admin/reviewer
roles, recent chats from `utils/recentChats.ts`, user card with role badge; a drawer + bottom tabs on
phones). `/` is the daily briefing (`HomePage`, counting done by `utils/briefing.ts`, every number from
the backend). Fonts: Space Grotesk (headings) + Inter; animations only under
`prefers-reduced-motion: no-preference` (`styles/index.css`).

Rules: every page is wrapped in `ErrorBoundary` (see `App.tsx`); use `min-h-dvh`, not `100vh`;
test on a 390 px phone width and in WebKit as well as Chromium.

Every API call goes through `src/api/wake.ts` (`fetchWithWakeup`): when the free API host is asleep
it shows "Waking up the server…" (`components/common/WakeBanner.tsx`) and waits up to ~90 s instead
of failing.

Settings come from the ONE root `.env` (`vite.config.ts` → `envDir: ".."`); only `VITE_*` values reach the browser.

## Installable app and share previews

- `public/manifest.webmanifest` + `public/icons/` (192, 512, maskable 512, Apple touch 180) make AIm
  installable ("Add to Home Screen"); theme colour `#4338CA`.
- `public/sw.js` (registered only in production builds by `src/utils/registerServiceWorker.ts`) shows
  `public/offline.html` when a page is opened without a connection. It never caches API answers or old builds.
- `index.html` holds the description and the Open Graph / X tags; `__SITE_URL__` becomes `VITE_SITE_URL`
  (empty = the Vercel address) at build time, because share previews need absolute image URLs.
  `public/og-image.png` is the 1200 x 630 preview image.
- Redraw the icons and the share image after a logo change: `node scripts/make_icons.mjs`.
- Every page names itself in the browser tab (`components/common/PageTitle.tsx`, e.g. "Calendar · AIm").

## Lighthouse (mobile)

`scripts/lighthouse.mjs` measures the landing page, Home and Chat of a production build with the e2e
fake API served locally (steps in its header). 11 Dec 2026: landing 96 / 100 / 100 / 100, Home
96 / 100 / 100 / 100, Chat 99 / 100 / 100 / 100 (performance / accessibility / best practices / SEO).
The app code loads after sign-in (`main.tsx`), fonts don't block the first paint, and `robots.txt` exists.

`scripts/speed.mjs [goalId]` times the built app (`npm run build && npx vite preview --port 5173`) against
the real local API: first load (empty cache) and revisit, on a laptop and on a throttled phone (1.6 Mbps,
150 ms, CPU ×4). 12 Dec 2026 phone numbers: first paint 1.3–1.8 s, page ready 3.8–8.1 s (it waits for
the DEV database over the internet); revisit first paint 0.4–0.6 s with about 1 kB of JS fetched.

`scripts/user-test.mjs <out-dir> [T1,T4,…]` is the real-user test driver (throwaway user, real API and
models); results are in `docs/USER_TEST_2026-12-12.md`.

## Hosting (Vercel)

`vercel.json` sends every path to `/index.html`, so links such as `/teams/<id>` and `/join/<token>`
work when opened directly or refreshed (React Router reads the path in the browser). Vercel serves a
real file first and applies the rewrite only when no file has that path, so `/assets/*.js`, CSS and
images are served as normal. (JSON allows no comments, so this note is its header.) Build settings:
root folder `frontend`, `npm run build`, output `dist`; the `VITE_*` values are listed in `docs/DEPLOY.md`.

## End-to-end tests

`npm run e2e` (also in `scripts/qa.sh`): `e2e/main-flow.spec.ts` plays plan → approve → Busy now → Move them → Undo in desktop Chromium (1280 px) and WebKit iPhone 13. Playwright starts its own Vite on port 5180; every API call is answered by `e2e/fakeApi.ts`, so no backend, database or model is used. `e2e/phone-a11y.spec.ts` checks every page at 375 px (no sideways scroll, nothing cut off, tap targets ≥ 44 px, no serious axe findings) and `e2e/phone-states.spec.ts` runs the same checks (`e2e/phoneChecks.ts`) on opened states: notification centre, plan card with links/budget/👎 form, a saved goal with links and budget, the reviewer queue, reminder settings. `e2e/legal.spec.ts` opens the four public legal pages (`/legal/privacy|terms|ai-disclaimer|contact`, texts in `src/content/legal.ts`, mounted by `main.tsx` before sign-in) at 375 px and follows the links from the You page and the consent screen. `e2e/onboarding.spec.ts` plays the first-run welcome, tour and empty Goals screen; the fake API marks the welcome as seen for every other spec (`installFakeApi(page, extra, { welcome: true })` shows it). First time on a machine: `npx playwright install chromium webkit`.
