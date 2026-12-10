// main.tsx — Entry point: boot animation (once per session), sign-in gate, data cache (TanStack Query), router, then the app.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { AuthGate } from "./auth/AuthGate";
import { BootSplash } from "./components/brand/BootSplash";
import "./styles/index.css";
import { listenForStaleChunks } from "./utils/lazyWithReload";

listenForStaleChunks(); // a stale tab after a deploy reloads once to get the new build

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 30_000 } } });

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BootSplash>
    <AuthGate>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <App />
        </BrowserRouter>
      </QueryClientProvider>
    </AuthGate>
    </BootSplash>
  </React.StrictMode>,
);
