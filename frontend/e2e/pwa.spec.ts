// pwa.spec.ts — The app is installable and shareable: the manifest names AIm with real icons, the
// offline page is self-contained and phone-ready, share previews carry an absolute image URL, and
// every page names itself in the tab.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts, e2e/phoneChecks.ts.
import { expect, test } from "@playwright/test";
import { installFakeApi } from "./fakeApi";
import { checkPhonePage } from "./phoneChecks";

test("manifest, icons and share previews", async ({ page, request }) => {
  const manifest = await (await request.get("/manifest.webmanifest")).json();
  expect(manifest.name).toContain("AIm");
  expect(manifest.display).toBe("standalone");
  expect(manifest.theme_color).toBe("#4338CA");
  const purposes = manifest.icons.map((i: { purpose: string }) => i.purpose);
  expect(purposes).toContain("maskable");
  for (const icon of manifest.icons) {
    const answer = await request.get(icon.src);
    expect(answer.ok(), icon.src).toBe(true);
    expect(answer.headers()["content-type"]).toContain(icon.type === "image/png" ? "image/png" : "svg");
  }
  expect((await request.get("/icons/apple-touch-icon.png")).ok()).toBe(true);
  expect((await request.get("/og-image.png")).ok()).toBe(true);

  await installFakeApi(page);
  await page.goto("/");
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute("href", "/manifest.webmanifest");
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute("content", "#4338CA");
  await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", /any goal/);
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", /^https:\/\/.+\/og-image\.png$/);
  await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
});

const TITLES = [
  ["/", "AIm: plan anything · What's your AIm?"],
  ["/calendar", "Calendar · AIm"],
  ["/you", "You and settings · AIm"],
] as const;
for (const [path, title] of TITLES) {
  test(`${path} names itself in the tab`, async ({ page }) => {
    // one fresh page per path: WebKit can report a late second navigation that interrupts a chained goto
    await installFakeApi(page);
    await page.goto(path);
    await expect(page).toHaveTitle(title);
  });
}

test.describe("at 375 px", () => {
  test.use({ viewport: { width: 375, height: 740 } });
  test("the offline page is self-contained and phone-ready", async ({ page }) => {
    const external: string[] = [];
    page.on("request", (r) => {
      if (!r.url().startsWith(new URL(page.url() || "http://localhost").origin) && !r.url().startsWith("http://localhost")) {
        external.push(r.url());
      }
    });
    await page.goto("/offline.html");
    await expect(page.getByRole("heading", { level: 1, name: "You're offline" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
    await checkPhonePage(page, "offline page");
    expect(external).toEqual([]);
  });
});
