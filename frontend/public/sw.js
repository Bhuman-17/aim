// sw.js — AIm's service worker: makes the app installable and shows offline.html when a page is
// opened without a connection. Deliberately small: it never caches API answers (they hold personal
// plans) and never serves an old app build; only the offline page and its icons are kept.
// Registered by: src/utils/registerServiceWorker.ts (production builds only).
// Tested in: e2e/pwa.spec.ts (manifest, icons, offline page), src/utils/registerServiceWorker.test.ts.
const CACHE = "aim-offline-v1";
const OFFLINE_URL = "/offline.html";
const KEEP = [OFFLINE_URL, "/aim-icon.svg", "/favicon.svg"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(KEEP)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
    return;
  }
  const url = new URL(request.url);
  if (url.origin === self.location.origin && KEEP.includes(url.pathname)) {
    event.respondWith(fetch(request).catch(() => caches.match(request)));
  }
});
