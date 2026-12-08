// phone-a11y.spec.ts — Every page at 375 px (small iPhone), in Chromium and WebKit, against the fake API:
//   * no sideways scrolling;
//   * no control cut off at the screen edge;
//   * tap targets at least 44 x 44 px (buttons, links outside running text, fields, selects, summaries);
//   * axe (WCAG 2.1 A and AA rules): no serious or critical problems. Minor and moderate findings are
//     printed so they can be looked at, but don't fail the run.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts, @axe-core/playwright.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import type { Goal, GoalProgress, TeamDetail } from "../src/types/api";
import { installFakeApi } from "./fakeApi";

test.use({ viewport: { width: 375, height: 812 } });

const DEADLINE = new Date(Date.now() + 30 * 24 * 3_600_000).toISOString();
const day = (offset: number) => new Date(Date.now() + offset * 24 * 3_600_000).toISOString().slice(0, 10);

const GOAL: Goal = {
  id: "g1", space_id: "sp1", goal_type: null, domain: "fitness", plan_shape: "routine",
  title: "Run 5 km without stopping, three easy runs a week", deadline: DEADLINE, priority: "medium",
  importance: "normal", priority_score: 50, status: "planned", created_at: "2026-12-01T00:00:00Z",
};
const PROGRESS: GoalProgress = {
  goal_id: "g1", title: GOAL.title, domain: "fitness", plan_shape: "routine", deadline: DEADLINE,
  total_minutes: 600, done_minutes: 200, left_minutes: 400, percent: 33, due_minutes: 300, pace: "behind",
  sessions_done: 3, sessions_missed: 1, sessions_left: 5, next_session: new Date(Date.now() + 3_600_000).toISOString(),
  burndown: [
    { day: day(-7), ideal: 600, actual: 600 },
    { day: day(0), ideal: 450, actual: 400 },
    { day: day(23), ideal: 0, actual: null },
  ],
  weeks: [{ week_start: day(-7), planned: 300, actual: 200 }],
  steps: [{ position: 1, title: "Easy walk-run with a very long title that has to wrap", est_minutes: 120, done_minutes: 40, percent: 33 }],
};
const TEAM: TeamDetail = {
  id: "t1", name: "Running club", my_role: "owner", invitations: [], workload: [
    { user_id: "u2", name: "Bob", steps: 1, estimate_minutes: 120, booked_minutes: 60, done_minutes: 0 },
  ],
  members: [
    { user_id: "u1", name: "E2E Tester", email: "e2e@example.com", role: "owner", is_me: true },
    { user_id: "u2", name: "Bob", email: "bob@example.com", role: "member", is_me: false },
  ],
  goals: [{
    id: "g2", title: "Club relay", deadline: DEADLINE, status: "planned", shared_by: "u2",
    steps: [{ id: "s1", position: 1, title: "Book the track", est_minutes: 120, assignee_id: "u2" }],
  }],
};

const PAGES: { path: string; ready: (page: Page) => Promise<void> }[] = [
  { path: "/", ready: (p) => expect(p.getByRole("heading", { name: "Am I on track?" })).toBeVisible() },
  { path: "/chat", ready: (p) => expect(p.getByLabel("Message AIm")).toBeVisible() },
  { path: "/notes", ready: (p) => expect(p.getByRole("heading", { name: "Notes", level: 1 })).toBeVisible() },
  { path: "/calendar", ready: (p) => expect(p.locator(".fc-timegrid-body")).toBeVisible({ timeout: 30_000 }) },
  { path: "/goals", ready: (p) => expect(p.getByRole("heading", { name: "Goals" })).toBeVisible() },
  { path: "/goals/g1", ready: (p) => expect(p.getByRole("heading", { name: "Upcoming sessions" })).toBeVisible({ timeout: 30_000 }) },
  { path: "/dashboard", ready: (p) => expect(p.locator("svg.recharts-surface").first()).toBeVisible({ timeout: 30_000 }) },
  { path: "/teams", ready: (p) => expect(p.getByRole("heading", { name: "Teams" })).toBeVisible() },
  { path: "/teams/t1", ready: (p) => expect(p.getByRole("heading", { name: "Running club" })).toBeVisible({ timeout: 30_000 }) },
  { path: "/settings", ready: (p) => expect(p.getByRole("button", { name: "Save" })).toBeVisible() },
  { path: "/operations", ready: (p) => expect(p.getByRole("heading", { name: "Operations" })).toBeVisible({ timeout: 30_000 }) },
];

interface Box { what: string; x: number; right: number; width: number; height: number }

/** Every visible control on the page, with its box (in CSS px). Links inside running text are left out:
 * WCAG's target-size rule exempts them, and the text around them sets their height. */
function controls(page: Page): Promise<Box[]> {
  return page.evaluate(() => {
    const selector = "button, a[href], input:not([type=checkbox]):not([type=radio]):not([type=hidden]), select, textarea, summary";
    return [...document.querySelectorAll<HTMLElement>(selector)]
      .filter((el) => {
        const style = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        const hidden = style.visibility === "hidden" || style.display === "none" || r.width === 0 || r.height === 0;
        const srOnly = r.width <= 1 && r.height <= 1;
        const inText = el.tagName === "A" && el.closest("p") !== null;
        return !hidden && !srOnly && !inText && !el.closest(".fc-view-harness"); // the grid itself: by hand
      })
      .map((el) => {
        const r = el.getBoundingClientRect();
        const name = (el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 40);
        return { what: `${el.tagName.toLowerCase()} "${name}"`, x: r.left, right: r.right, width: r.width, height: r.height };
      });
  });
}

for (const { path, ready } of PAGES) {
  test(`375 px and accessibility: ${path}`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const api = await installFakeApi(page, ({ method, path: p }) => {
      if (method === "GET" && p === "/goals") return { json: [GOAL] };
      if (method === "GET" && p === "/goals/g1") return { json: GOAL };
      if (method === "GET" && p === "/progress") return { json: { goals: [PROGRESS], weeks: PROGRESS.weeks } };
      if (method === "GET" && p === "/teams") return { json: [{ id: "t1", name: TEAM.name, role: "owner", member_count: 2 }] };
      if (method === "GET" && p === "/teams/t1") return { json: TEAM };
      if (method === "GET" && p === "/teams/t1/free-slots") return { json: [] };
      return undefined;
    });

    await page.goto(path);
    await ready(page);

    const width = await page.evaluate(() => window.innerWidth);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);

    const boxes = await controls(page);
    expect(boxes.length).toBeGreaterThan(0);
    const cut = boxes.filter((b) => b.x < -0.5 || b.right > width + 0.5).map((b) => b.what);
    expect(cut, "controls cut off at the screen edge").toEqual([]);
    const small = boxes.filter((b) => b.height < 43.5 || b.width < 43.5).map((b) => `${b.what} ${Math.round(b.width)}x${Math.round(b.height)}`);
    expect(small, "tap targets under 44 x 44 px").toEqual([]);

    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    const minor = results.violations.filter((v) => !serious.includes(v));
    if (minor.length) console.log(`${path}: minor axe findings: ${minor.map((v) => `${v.id} (${v.nodes.length})`).join(", ")}`);
    expect(
      serious.map((v) => `${v.id}: ${v.help} -> ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`),
      "serious or critical axe findings",
    ).toEqual([]);

    expect(api.unknown).toEqual([]);
    expect(errors).toEqual([]);
  });
}
