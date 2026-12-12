// screens.spec.ts — Screenshots of every tab, laptop (1280 px) and iPhone, into docs/screens/<SCREENS_DIR>/
// for reviews and the README. Off by default (it checks nothing new): run with
//   SCREENS=1 SCREENS_DIR=day12 npx playwright test e2e/screens.spec.ts
// Called by: a person, by hand.  Calls: e2e/fakeApi.ts, e2e/fixtures.ts (no real backend or model).
// Tested in: itself (each page must be ready before its picture is taken).
import { expect, test, type Page } from "./test";
import { installFakeApi } from "./fakeApi";
import { withGoalAndTeam } from "./fixtures";

test.skip(!process.env.SCREENS, "screenshots only with SCREENS=1");

const DIR = `../docs/screens/${process.env.SCREENS_DIR ?? "latest"}`;

const TABS: { name: string; path: string; ready: (page: Page) => Promise<void> }[] = [
  { name: "today", path: "/", ready: (p) => expect(p.getByRole("heading", { name: "Am I on track?" })).toBeVisible() },
  { name: "new-plan", path: "/plans/new", ready: (p) => expect(p.getByLabel("Message AIm")).toBeVisible() },
  { name: "plans", path: "/plans", ready: (p) => expect(p.getByRole("heading", { name: "Plans", level: 1 })).toBeVisible() },
  { name: "plan-detail", path: "/plans/g1", ready: (p) => expect(p.getByRole("heading", { name: "Upcoming sessions" })).toBeVisible({ timeout: 30_000 }) },
  { name: "calendar", path: "/calendar", ready: (p) => expect(p.locator(".fc-timegrid-body")).toBeVisible({ timeout: 30_000 }) },
  { name: "insights", path: "/insights", ready: (p) => expect(p.getByRole("region", { name: "Plan vs actual" })).toBeVisible({ timeout: 30_000 }) },
  { name: "library", path: "/library", ready: (p) => expect(p.getByRole("heading", { name: "Library", level: 1 })).toBeVisible() },
  { name: "you", path: "/you", ready: (p) => expect(p.getByRole("button", { name: "Save", exact: true })).toBeVisible() },
];

for (const { name, path, ready } of TABS) {
  test(`screenshot: ${name}`, async ({ page }, info) => {
    await installFakeApi(page, withGoalAndTeam);
    await page.goto(path);
    await ready(page);
    await page.evaluate(() => document.fonts.ready);
    const device = info.project.name.startsWith("iphone") ? "iphone" : "laptop";
    // the screen as the user sees it: a full-page capture stamps the fixed tab bar mid-page on a phone
    await page.screenshot({ path: `${DIR}/${name}-${device}.png` });
  });
}
