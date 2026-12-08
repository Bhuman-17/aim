// playwright.config.ts — End-to-end tests (e2e/*.spec.ts) in desktop Chromium (1280 px) and WebKit iPhone.
// Run: npm run e2e (also part of scripts/qa.sh).  Starts its own Vite on port 5180 with local sign-in and
// an API address that does not exist (http://api.e2e.test): every API call is answered by e2e/fakeApi.ts,
// so no real backend, database or model is touched and nothing costs money.
import { defineConfig, devices } from "@playwright/test";

const PORT = 5180;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: true,
  // Two at a time: dev-mode Vite compiles each lazy page (Calendar, Progress, Team) on first visit, and
  // more browsers at once made those first visits slower than the waits on an ordinary laptop.
  workers: 2,
  retries: 0,
  reporter: [["list"]],
  use: { baseURL: `http://localhost:${PORT}`, trace: "retain-on-failure", reducedMotion: "reduce" },
  projects: [
    { name: "laptop-chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 900 } } },
    { name: "iphone-webkit", use: { ...devices["iPhone 13"] } },
  ],
  webServer: {
    command: `npx vite --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: false,
    timeout: 120_000,
    env: { VITE_AUTH_MODE: "local", VITE_API_URL: "http://api.e2e.test/api/v1" },
  },
});
