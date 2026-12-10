// vite.config.ts — Dev server, build and test settings for the frontend.
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  envDir: "..", // the one .env in the project root; Vite exposes only VITE_* values to the browser
  server: { port: 5173 },
  // Scan every page up front, lazy ones included, so the dev server never finds a new dependency mid-session
  // and force-reloads the open tab (that aborted browser tests, and is jarring when developing).
  optimizeDeps: { entries: ["index.html", "src/**/*.tsx", "!src/**/*.test.tsx", "!src/test/**"] },
  test: {
    environment: "jsdom",
    globals: true, // lets Testing Library clean up the DOM after every test automatically
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"], // e2e/*.spec.ts run in Playwright, not here
    // 26 files run in parallel; on a busy laptop (OneDrive syncing the folder) a test with a dynamic
    // import can pass 5 s. A passing test is never slowed down; a hung one gives up after 15 s.
    testTimeout: 15_000,
  },
});
