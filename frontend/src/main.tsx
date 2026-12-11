// main.tsx — Entry point: boot animation (once per session), sign-in gate, data cache (TanStack Query), router,
// then the app (loaded lazily, after sign-in).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React, { Suspense } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router";
import { AuthGate } from "./auth/AuthGate";
import { BootSplash } from "./components/brand/BootSplash";
import { LegalPage, legalSlug } from "./pages/LegalPage";
import "./styles/index.css";
import { initErrorReporting } from "./utils/errorReporting";
import { lazyWithReload, listenForStaleChunks } from "./utils/lazyWithReload";
import { registerServiceWorker } from "./utils/registerServiceWorker";

listenForStaleChunks(); // a stale tab after a deploy reloads once to get the new build
void initErrorReporting(); // Sentry, only when VITE_SENTRY_DSN is set; never sends what people type
registerServiceWorker(); // installable app + offline page (production builds only)

// The app loads after sign-in, so the public landing page doesn't download it (faster first visit).
const App = lazyWithReload(() => import("./App"));

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 30_000 } } });

// The legal pages are public: they render on their own, before (and without) sign-in.
const legal = legalSlug(window.location.pathname);

ReactDOM.createRoot(document.getElementById("root")!).render(
  legal ? (
    <React.StrictMode>
      <LegalPage slug={legal} />
    </React.StrictMode>
  ) : (
  <React.StrictMode>
    <BootSplash>
    <AuthGate>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <Suspense fallback={<p role="status" className="p-8 text-muted">Loading…</p>}>
            <App />
          </Suspense>
        </BrowserRouter>
      </QueryClientProvider>
    </AuthGate>
    </BootSplash>
  </React.StrictMode>
  ),
);
