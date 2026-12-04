// vite.config.ts — Dev server, build and test settings for the frontend.
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  envDir: "..", // the one .env in the project root; Vite exposes only VITE_* values to the browser
  server: { port: 5173 },
  test: {
    environment: "jsdom",
    globals: true, // lets Testing Library clean up the DOM after every test automatically
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"], // e2e/*.spec.ts run in Playwright, not here
  },
});
