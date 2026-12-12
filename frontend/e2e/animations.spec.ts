// animations.spec.ts — The Lottie animations really play in a browser, and with "reduce motion" they
// stand still (the first frame as a picture). Checked on the Home page's runner.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts (no real backend).
import { expect, test, type Page } from "./test";
import { installFakeApi } from "./fakeApi";

async function runnerOn(page: Page) {
  const runner = page.locator('[data-animation="runner"]').first();
  await expect(runner.locator("svg")).toBeVisible({ timeout: 30_000 });
  return { runner, first: await runner.innerHTML() };
}

test("the runner animation moves", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await installFakeApi(page);
  await page.goto("/");
  const { runner, first } = await runnerOn(page);
  await expect(runner).not.toHaveAttribute("data-still", /.*/);
  // a busy machine can hold frames back, so wait for the next frame instead of a fixed time
  await expect.poll(() => runner.innerHTML(), { timeout: 10_000 }).not.toBe(first);
});

test("with reduce motion it stands still", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await installFakeApi(page);
  await page.goto("/");
  const { runner, first } = await runnerOn(page);
  await expect(runner).toHaveAttribute("data-still", "true");
  // still the same picture after several animation frames have passed
  await page.evaluate(
    () => new Promise<void>((done) => {
      let left = 30;
      const tick = () => (--left > 0 ? requestAnimationFrame(tick) : done());
      requestAnimationFrame(tick);
    }),
  );
  expect(await runner.innerHTML()).toBe(first);
});
