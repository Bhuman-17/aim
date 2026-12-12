// layout.spec.ts — Pages use the screen: at 1366 and 1920 px the content starts near the sidebar and the
// space left and right of it is the same; nothing scrolls sideways at any width; the notification popup
// opens inside the screen, above the page, and a click outside or Esc closes it (laptop and iPhone).
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts, e2e/fixtures.ts.
// Tested in: itself.
import { expect, test } from "./test";
import { installFakeApi } from "./fakeApi";
import { withGoalAndTeam } from "./fixtures";

const PAGES = ["/", "/plans", "/plans/g1", "/plans/new", "/calendar", "/insights", "/library", "/you"];
const CENTRED = new Set(["/plans/new"]); // a conversation keeps a readable line length

for (const path of PAGES) {
  test(`${path} uses the width at every screen size`, async ({ page }, info) => {
    const phone = info.project.name.startsWith("iphone");
    await installFakeApi(page, withGoalAndTeam);
    for (const width of phone ? [390] : [1366, 1920]) {
      await page.setViewportSize({ width, height: phone ? 844 : 1000 });
      await page.goto(path);
      await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
      const m = await page.evaluate(() => {
        const content = document.querySelector("main > *")!.getBoundingClientRect();
        const side = [...document.querySelectorAll("aside")].find((a) => a.offsetWidth > 0)?.getBoundingClientRect().right ?? 0;
        const doc = document.documentElement;
        return { left: content.left - side, right: doc.clientWidth - content.right, sideways: doc.scrollWidth - doc.clientWidth };
      });
      expect(m.sideways, `sideways scroll at ${width}`).toBeLessThanOrEqual(0);
      expect(Math.abs(m.left - m.right), `left ${m.left} and right ${m.right} at ${width}`).toBeLessThanOrEqual(2);
      if (!CENTRED.has(path)) expect(m.left, `empty space at ${width}`).toBeLessThanOrEqual(width * 0.1);
    }
  });
}

test("the notification popup is inside the screen and closes on Esc or a click outside", async ({ page }, info) => {
  const phone = info.project.name.startsWith("iphone");
  await installFakeApi(page, withGoalAndTeam);
  for (const [width, height] of phone ? [[390, 844]] : [[1366, 768], [1920, 1080]]) {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    const bell = page.getByRole("button", { name: /^Notifications/ }).filter({ visible: true });
    const popup = page.getByRole("dialog", { name: "Notifications" });
    await bell.click();
    await expect(popup).toBeVisible();
    const box = (await popup.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.y).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(width);
    expect(box.y + box.height).toBeLessThanOrEqual(height);
    const onTop = await popup.evaluate((el) => {
      const r = el.getBoundingClientRect();
      return [[r.left + 8, r.top + 30], [r.right - 8, r.top + 30]].every(([x, y]) => el.contains(document.elementFromPoint(x, y)));
    });
    expect(onTop, "nothing covers or cuts the popup").toBe(true);
    await page.keyboard.press("Escape");
    await expect(popup).toBeHidden();
    await bell.click();
    await expect(popup).toBeVisible();
    await page.mouse.click(width / 2, height - 120);
    await expect(popup).toBeHidden();
  }
});
