// registerServiceWorker.ts — Registers public/sw.js (installable app + offline page) in production builds.
// Called by: main.tsx.  Calls: navigator.serviceWorker.
// Tested in: utils/registerServiceWorker.test.ts.
// Never in development or tests: a service worker there would keep serving stale pages to Vite.

export function registerServiceWorker(isProduction: boolean = import.meta.env.PROD): boolean {
  if (!isProduction || typeof navigator === "undefined" || !("serviceWorker" in navigator)) return false;
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      // No offline page this time; the app itself works the same.
    });
  });
  return true;
}
