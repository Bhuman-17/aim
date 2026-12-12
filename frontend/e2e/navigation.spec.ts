// navigation.spec.ts — Every sidebar link (laptop) or tab (phone) opens its page without an error, and a
// stale tab after a deploy (a page's code chunk is gone) reloads once and then shows the page.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts (no real backend or model).
import { expect, test, type Page } from "./test";
import { installFakeApi } from "./fakeApi";

function watchErrors(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    // the fake API answers some background calls with 404; only app errors count here
    if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text());
  });
  return errors;
}

test("every navigation link opens its page", async ({ page }) => {
  const errors = watchErrors(page);
  await installFakeApi(page);
  await page.goto("/");
  const laptop = (page.viewportSize()?.width ?? 0) >= 1024;
  const nav = page.getByRole("navigation", { name: laptop ? "Main" : "Tabs" });
  await expect(nav).toBeVisible();
  const links = nav.getByRole("link");
  const count = await links.count();
  expect(count).toBe(4); // Today, Plans, Calendar, Insights (+ More on phones, a button)
  const extra = laptop ? [page.getByRole("link", { name: "Library" }), page.getByRole("link", { name: "You and settings" })] : [];
  for (let i = 0; i < count + extra.length; i++) {
    const link = i < count ? links.nth(i) : extra[i - count];
    const href = await link.getAttribute("href");
    await link.click();
    await expect(page).toHaveURL(new RegExp(`${(href ?? "/").replace(/[?]/g, "\\?")}$`));
    await expect(page.locator("main")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole("alert").filter({ hasText: /Something went wrong|couldn't load this page/i })).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});

test("a stale page chunk reloads the app once, then the page shows", async ({ page }) => {
  await installFakeApi(page);
  let failed = 0;
  let loads = 0;
  page.on("load", () => loads++);
  // until the app reloads, every request for the Calendar page's code fails, like an old file name after
  // a deploy (the built app also prefetches it at startup, so the first failure can be that prefetch)
  await page.route(/\/(src\/pages\/CalendarPage\.tsx|assets\/CalendarPage-[\w-]+\.js)$/, (route) => {
    if (loads <= 1) {
      failed++;
      return route.fulfill({ status: 404, body: "gone" });
    }
    return route.continue();
  });
  await page.goto("/");
  await expect(page.locator("main")).toBeVisible();
  const reloaded = page.waitForEvent("load");
  await page.evaluate(() => {
    window.history.pushState({}, "", "/calendar");
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  await reloaded;
  await expect(page.locator(".fc-timegrid-body")).toBeVisible({ timeout: 30_000 });
  expect(failed).toBeGreaterThanOrEqual(1);
  expect(loads).toBe(2); // reloaded exactly once
  expect(await page.evaluate(() => sessionStorage.getItem("aim.chunk-reload-at"))).not.toBeNull();
});

const OLD_ADDRESSES = [
  ["/goals", "/plans"],
  ["/dashboard", "/insights"],
  ["/notes", "/library"],
  ["/settings", "/you"],
  ["/chat?new=1", "/plans/new?new=1"],
  ["/chats", "/plans"],
  ["/teams", "/"],
] as const;
for (const [from, to] of OLD_ADDRESSES) {
  // one fresh page per address: WebKit reports the previous page's client-side redirect late, which
  // interrupted a chained goto (e2e run 12 Dec)
  test(`old address ${from} leads to ${to}`, async ({ page }) => {
    await installFakeApi(page);
    await page.goto(from);
    await expect.poll(() => {
      const url = new URL(page.url());
      return url.pathname + url.search;
    }).toBe(to);
  });
}

test("switching between the main tabs takes under 300 ms once each has been opened", async ({ page }) => {
  // UI must-have (12 Dec): measured in the page, from the click to the new page's heading on screen
  await installFakeApi(page);
  await page.goto("/");
  const laptop = (page.viewportSize()?.width ?? 0) >= 1024;
  const links = page.getByRole("navigation", { name: laptop ? "Main" : "Tabs" }).getByRole("link");
  const count = await links.count();
  const heading = () => page.evaluate(() => document.querySelector("main h1")?.textContent ?? "");
  for (let i = 0; i < count; i++) {
    await links.nth(i).click(); // first visit: loads the page's code and data
    await expect(page.locator("main h1")).toBeVisible({ timeout: 30_000 });
  }
  const slow: string[] = [];
  for (let i = 0; i < count; i++) {
    const before = await heading();
    const start = await page.evaluate(() => performance.now());
    await links.nth(i).click();
    const ms = await page.evaluate(
      async ({ before, start }) => {
        await new Promise<void>((done) => {
          const check = () => {
            const h = document.querySelector("main h1")?.textContent ?? "";
            if (h && h !== before) done();
            else requestAnimationFrame(check);
          };
          check();
        });
        return performance.now() - start;
      },
      { before, start },
    );
    if (ms > 300) slow.push(`${await links.nth(i).getAttribute("href")}: ${Math.round(ms)} ms`);
  }
  expect(slow).toEqual([]);
});
