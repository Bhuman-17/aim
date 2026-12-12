// phone-a11y.spec.ts — Every page at 375 px (small iPhone), in Chromium and WebKit, against the fake API:
//   * no sideways scrolling;
//   * no control cut off at the screen edge;
//   * tap targets at least 44 x 44 px (buttons, links outside running text, fields, selects, summaries);
//   * axe (WCAG 2.1 A and AA rules): no serious or critical problems. Minor and moderate findings are
//     printed so they can be looked at, but don't fail the run.
// The checks themselves live in e2e/phoneChecks.ts; e2e/phone-states.spec.ts runs them on opened states.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts, e2e/phoneChecks.ts.
import { expect, test, type Page } from "./test";
import { installFakeApi } from "./fakeApi";
import { withGoalAndTeam } from "./fixtures";
import { checkPhonePage } from "./phoneChecks";

test.use({ viewport: { width: 375, height: 812 } });

const PAGES: { path: string; ready: (page: Page) => Promise<void> }[] = [
  { path: "/", ready: (p) => expect(p.getByRole("heading", { name: "Am I on track?" })).toBeVisible() },
  { path: "/plans/new", ready: (p) => expect(p.getByLabel("Message AIm")).toBeVisible() },
  { path: "/library", ready: (p) => expect(p.getByRole("heading", { name: "Library", level: 1 })).toBeVisible() },
  { path: "/calendar", ready: (p) => expect(p.locator(".fc-timegrid-body")).toBeVisible({ timeout: 30_000 }) },
  { path: "/plans", ready: (p) => expect(p.getByRole("heading", { name: "Plans", level: 1 })).toBeVisible() },
  { path: "/plans/g1", ready: (p) => expect(p.getByRole("heading", { name: "Upcoming sessions" })).toBeVisible({ timeout: 30_000 }) },
  { path: "/plans/g1?tab=Changes", ready: (p) => expect(p.getByText("Plan created")).toBeVisible({ timeout: 30_000 }) },
  { path: "/plans/g1?tab=Files", ready: (p) => expect(p.getByRole("button", { name: "+ Add a PDF" })).toBeVisible({ timeout: 30_000 }) },
  { path: "/insights", ready: (p) => expect(p.getByRole("region", { name: "Plan vs actual" })).toBeVisible({ timeout: 30_000 }) },
  { path: "/teams", ready: (p) => expect(p.getByRole("heading", { name: "Teams" })).toBeVisible() },
  { path: "/teams/t1", ready: (p) => expect(p.getByRole("heading", { name: "Running club" })).toBeVisible({ timeout: 30_000 }) },
  { path: "/you", ready: (p) => expect(p.getByRole("button", { name: "Save", exact: true })).toBeVisible() },
  { path: "/operations", ready: (p) => expect(p.getByRole("heading", { name: "Operations" })).toBeVisible({ timeout: 30_000 }) },
];

for (const { path, ready } of PAGES) {
  test(`375 px and accessibility: ${path}`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const api = await installFakeApi(page, withGoalAndTeam, { me: { teams_enabled: path.startsWith("/teams") } }); // Teams: hidden unless the server enables them

    await page.goto(path);
    await ready(page);

    await checkPhonePage(page, path);

    expect(api.unknown).toEqual([]);
    expect(errors).toEqual([]);
  });
}
