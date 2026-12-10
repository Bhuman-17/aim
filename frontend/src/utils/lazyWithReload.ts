// lazyWithReload.ts — React.lazy for pages, plus a fix for stale tabs after a deploy: when a page's code
// chunk fails to load (the old file names are gone from the server), reload the app ONCE so the tab
// gets the new build. A second failure within a minute is shown by the page's ErrorBoundary as usual,
// so a real outage never becomes a reload loop. Vite's own "vite:preloadError" is handled the same way.
// Called by: App.tsx (every lazy page), main.tsx (listenForStaleChunks).
// Tested in: utils/lazyWithReload.test.ts, e2e/navigation.spec.ts.
import { lazy, type ComponentType } from "react";

export const RELOAD_KEY = "aim.chunk-reload-at";
const WINDOW_MS = 60_000;

/** Reload once if we haven't just done so. Returns true when a reload was started. */
export function reloadOnce(now = Date.now(), reload: () => void = () => window.location.reload()): boolean {
  let last = 0;
  try {
    last = Number(sessionStorage.getItem(RELOAD_KEY) || 0);
  } catch {
    return false; // storage blocked: never risk a loop
  }
  if (now - last < WINDOW_MS) return false;
  try {
    sessionStorage.setItem(RELOAD_KEY, String(now));
  } catch {
    return false;
  }
  reload();
  return true;
}

export function lazyWithReload<T extends ComponentType<object>>(load: () => Promise<{ default: T }>) {
  return lazy(() =>
    load().catch((error: unknown) => {
      if (reloadOnce()) return new Promise<{ default: T }>(() => {}); // the page is reloading
      throw error;
    }),
  );
}

export function listenForStaleChunks(target: Window = window) {
  target.addEventListener("vite:preloadError", (event) => {
    if (reloadOnce()) event.preventDefault(); // don't also throw: the reload brings the new build
  });
}
