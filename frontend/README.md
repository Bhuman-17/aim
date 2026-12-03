# frontend/

React 18 + Vite + TypeScript + Tailwind + TanStack Query. Auth0 when `VITE_AUTH_MODE=auth0`.

| Folder | What lives there |
| --- | --- |
| `src/pages/` | One file per screen (`<Name>Page.tsx`). Pages arrange components and call hooks. |
| `src/components/` | Reusable pieces, grouped by area: `common/` (ErrorBoundary, ConsentGate), `layout/`, `brand/`, `chat/` (question and plan cards), `calendar/` (FullCalendar week grid, re-plan card, sheets), later `charts/`, `team/`. |
| `src/hooks/` | Data hooks (`use<Thing>`): fetch, cache, refresh. Pages never call `fetch` directly. |
| `src/api/` | `apiClient.ts` (the only place that talks HTTP) and one object per backend resource. |
| `src/types/` | TypeScript shapes matching `backend/app/schemas/`. Same field names. |
| `src/auth/` | Sign-in gate; hands the token to `apiClient`. |
| `src/utils/` | Small display helpers. Scheduling maths lives in the backend, not here. |

Rules: every page is wrapped in `ErrorBoundary` (see `App.tsx`); use `min-h-dvh`, not `100vh`;
test on a 390 px phone width and in WebKit as well as Chromium.

Settings come from the ONE root `.env` (`vite.config.ts` → `envDir: ".."`); only `VITE_*` values reach the browser.
