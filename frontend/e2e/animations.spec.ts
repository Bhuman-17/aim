// animations.spec.ts — The Lottie animations really play in a browser, and with "reduce motion" they
// stand still (the first frame as a picture). Checked on the Home page's runner.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts (no real backend).
import { expect, test, type Page } from "@playwright/test";
import { installFakeApi } from "./fakeApi";

async function frames(page: Page) {
  const runner = page.locator('[data-animation="runner"]').first();
  await expect(runner.locator("svg")).toBeVisible({ timeout: 30_000 });
  const first = await runner.innerHTML();
  await page.waitForTimeout(700);
  return { runner, first, later: await runner.innerHTML() };
}

test("the runner animation moves", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await installFakeApi(page);
  await page.goto("/");
  const { runner, first, later } = await frames(page);
  await expect(runner).not.toHaveAttribute("data-still", /.*/);
  expect(later).not.toBe(first);
});

test("with reduce motion it stands still", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await installFakeApi(page);
  await page.goto("/");
  const { runner, first, later } = await frames(page);
  await expect(runner).toHaveAttribute("data-still", "true");
  expect(later).toBe(first);
});
