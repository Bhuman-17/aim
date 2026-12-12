// playwright.config.ts — End-to-end tests (e2e/*.spec.ts) in desktop Chromium (1280 px) and WebKit iPhone.
// Run: npm run e2e (also part of scripts/qa.sh).  Builds the app (dist-e2e/) and serves it with
// `vite preview` on port 5180, with local sign-in and
// an API address that does not exist (http://api.e2e.test): every API call is answered by e2e/fakeApi.ts,
// so no real backend, database or model is touched and nothing costs money.
import { defineConfig, devices } from "@playwright/test";

const PORT = 5180;
// 127.0.0.1, not "localhost": on this machine "localhost" can resolve to IPv6 or IPv4 while the server
// listens on one of them, and a page.goto then waited its full timeout with no request sent (12 Dec).
const HOST = "127.0.0.1";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: true,
  // A production build, not dev-mode Vite: dev mode compiled each lazy page on its first visit, and under
  // load those first visits outlasted the waits (one random failure per full run, 11-12 Dec).
  workers: 2,
  // One retry, and the list reporter prints it as "flaky": a retried pass is reported, never hidden.
  retries: 1,
  reporter: [["list"]],
  use: {
    baseURL: `http://${HOST}:${PORT}`,
    trace: "retain-on-failure",
    reducedMotion: "reduce",
    // the built app registers sw.js; blocked so e2e/fakeApi.ts answers every request
    serviceWorkers: "block",
  },
  projects: [
    { name: "laptop-chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 900 } } },
    { name: "iphone-webkit", use: { ...devices["iPhone 13"] } },
  ],
  webServer: {
    command: `npx vite build --outDir dist-e2e --emptyOutDir && npx vite preview --outDir dist-e2e --host ${HOST} --port ${PORT} --strictPort`,
    url: `http://${HOST}:${PORT}`,
    reuseExistingServer: false,
    timeout: 240_000,
    env: { VITE_AUTH_MODE: "local", VITE_API_URL: "http://api.e2e.test/api/v1" },
  },
});
