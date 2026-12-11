// navigation.spec.ts — Every sidebar link (laptop) or tab (phone) opens its page without an error, and a
// stale tab after a deploy (a page's code chunk is gone) reloads once and then shows the page.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts (no real backend or model).
import { expect, test, type Page } from "@playwright/test";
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
    // lazy pages (Calendar, Insights) compile on the first visit in dev mode
    await expect(page.locator("main")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole("alert").filter({ hasText: /Something went wrong|couldn't load this page/i })).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});

test("a stale page chunk reloads the app once, then the page shows", async ({ page }) => {
  await installFakeApi(page);
  let failed = 0;
  // the first request for the Calendar page's code fails, like an old file name after a deploy
  await page.route(/\/src\/pages\/CalendarPage\.tsx/, (route) => {
    if (failed++ === 0) return route.fulfill({ status: 404, body: "gone" });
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
  expect(failed).toBeGreaterThanOrEqual(2);
  expect(await page.evaluate(() => sessionStorage.getItem("aim.chunk-reload-at"))).not.toBeNull();
});

test("old addresses lead to their v2 pages", async ({ page }) => {
  await installFakeApi(page);
  for (const [from, to] of [["/goals", "/plans"], ["/dashboard", "/insights"], ["/notes", "/library"], ["/settings", "/you"], ["/chat?new=1", "/plans/new?new=1"], ["/chats", "/plans"], ["/teams", "/"]]) {
    await page.goto(from);
    await expect.poll(() => {
      const url = new URL(page.url());
      return url.pathname + url.search;
    }).toBe(to);
  }
});
