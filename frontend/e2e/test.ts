// test.ts — The `test` every e2e spec uses: Playwright's own, with each page cut off from the internet.
// On a slow or broken network (IPv6 on the dev laptop) a hanging Google Fonts request held back the
// page's "load" event past the test timeout: one random failure per full run (11-12 Dec). Now fonts get
// an empty stylesheet (system fonts show) and any other outside request fails at once, so no test
// depends on the network. A spec that stubs an outside service (trip.spec.ts: map tiles) registers its
// own route in the test, after this one, so its route wins.
// Called by: every e2e/*.spec.ts (import { expect, test } from "./test").  Calls: @playwright/test.
import { test as base } from "@playwright/test";

export * from "@playwright/test";

const LOCAL = new Set(["localhost", "127.0.0.1", "api.e2e.test"]);

export const test = base.extend({
  page: async ({ page }, provide) => {
    await page.route(
      (url) => !LOCAL.has(url.hostname),
      (route) =>
        /(^|\.)fonts\.(googleapis|gstatic)\.com$/.test(new URL(route.request().url()).hostname)
          ? route.fulfill({ status: 200, contentType: "text/css", body: "" })
          : route.abort("internetdisconnected"),
    );
    await provide(page);
  },
});
