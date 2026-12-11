// vite.config.ts — Dev server, build and test settings for the frontend, and the site URL in share previews.
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv, type Plugin } from "vite";
import { defineConfig } from "vitest/config";

// Share previews need absolute URLs: index.html's __SITE_URL__ becomes VITE_SITE_URL (the public site).
const DEFAULT_SITE_URL = "https://aim-six-psi.vercel.app";
function siteUrl(mode: string): Plugin {
  const url = (loadEnv(mode, "..", "VITE_").VITE_SITE_URL || DEFAULT_SITE_URL).replace(/\/+$/, "");
  return { name: "aim-site-url", transformIndexHtml: (html) => html.replaceAll("__SITE_URL__", url) };
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), siteUrl(mode)],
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
}));
