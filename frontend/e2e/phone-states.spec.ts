// phone-states.spec.ts — The phone checks (e2e/phoneChecks.ts) at 375 px on states a page only shows after
// a tap or with certain data: the open notification centre, a plan card with "Book and do" links, a budget,
// a picture and 👍/👎 (and the 👎 form open), a goal saved with links and budget, the reviewer queue with long
// items, Settings with quiet hours on, the first-run welcome and tour, and a plan shown while it is checked.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts, e2e/phoneChecks.ts.
import { expect, test } from "@playwright/test";
import type { AppNotification, Goal, ReviewItem } from "../src/types/api";
import { installFakeApi, type ExtraHandler, type FakeOptions } from "./fakeApi";
import { checkPhonePage } from "./phoneChecks";

test.use({ viewport: { width: 375, height: 812 } });

const DEADLINE = new Date(Date.now() + 30 * 24 * 3_600_000).toISOString();
const LONG = "A very long sentence that keeps going without a break so that it has to wrap on a small phone screen";

const GOAL: Goal = {
  id: "g1", space_id: "sp1", goal_type: null, domain: "travel", plan_shape: "countdown",
  title: "Family trip to Dubai in February with grandparents", deadline: DEADLINE, priority: "medium",
  importance: "normal", priority_score: 50, status: "planned", created_at: "2026-12-01T00:00:00Z",
  links: [
    { kind: "flight", label: "Flights Mumbai → Dubai (Google Flights)", url: "https://example.org/flights", source: "template" },
    { kind: "visa", label: "UAE tourist visa: official portal", url: "https://example.org/visa", source: "search: uae visa" },
  ],
  budget: {
    total_inr: 250000, per_person: false,
    lines: [
      { label: "Flights", percent: 40, amount_inr: 100000 },
      { label: "Stay", percent: 35, amount_inr: 87500 },
      { label: "Food, transport and tickets", percent: 25, amount_inr: 62500 },
    ],
  },
};

const NOTES: AppNotification[] = [
  { id: "n1", kind: "session_soon", title: "Starts in 15 min: Easy walk-run", body: LONG, link: "/calendar", plan_change_id: null, read_at: null, created_at: new Date().toISOString() },
  { id: "n2", kind: "goal_at_risk", title: "Behind on Family trip to Dubai", body: "You're 2 h behind the ideal line.", link: "/goals/g1", plan_change_id: null, read_at: null, created_at: new Date().toISOString() },
  { id: "n3", kind: "deadline_soon", title: "3 days left: visa documents", body: "", link: null, plan_change_id: null, read_at: new Date().toISOString(), created_at: new Date().toISOString() },
];

const at = new Date().toISOString();
const REVIEW: ReviewItem[] = [
  { id: "r1", source: "feedback", category: "plan", summary: `Me: plan a trip\nAIm: ${LONG} ${LONG}`, user_note: "wrong visa page", status: "open", note: "", created_at: at, updated_at: at },
  { id: "r2", source: "safety", category: "refuse: exam_cheating", summary: "", user_note: "", status: "open", note: "", created_at: at, updated_at: at },
  { id: "r3", source: "eval", category: "G005: escalation_recall", summary: "expected escalation, got allow", user_note: "", status: "escalated", note: "needs a prompt change", created_at: at, updated_at: at },
];

async function open(page: import("@playwright/test").Page, path: string, extra?: ExtraHandler, options?: FakeOptions) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const api = await installFakeApi(page, extra, options);
  await page.goto(path);
  return { api, errors };
}

test("375 px: the open notification centre", async ({ page }) => {
  const { api, errors } = await open(page, "/", ({ method, path }) => {
    if (method === "GET" && path === "/me/notifications") return { json: { unread: 2, items: NOTES } };
    if (method === "POST" && path === "/me/notifications/read") return { json: { unread: 0, items: NOTES } }; // opening marks them read
    return undefined;
  });
  await page.getByRole("button", { name: "Notifications, 2 new" }).filter({ visible: true }).first().click();
  const centre = page.getByRole("dialog", { name: "Notifications" });
  await expect(centre.getByRole("heading", { name: "Notifications" })).toBeVisible();
  await expect(centre.getByText("Starts in 15 min: Easy walk-run")).toBeVisible();
  await checkPhonePage(page, "notification centre");
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});

test("375 px: the first-run welcome and the tour", async ({ page }) => {
  const { api, errors } = await open(page, "/", undefined, { welcome: true });
  await expect(page.getByRole("heading", { name: "What's your AIm?" })).toBeVisible();
  await checkPhonePage(page, "welcome");
  await page.getByRole("button", { name: "Show me how it works" }).click();
  await expect(page.getByRole("heading", { name: "1. Today: ask AIm anything" })).toBeVisible();
  await checkPhonePage(page, "tour step 1");
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});

test("375 px: a plan shown while it is being checked", async ({ page }) => {
  const { api, errors } = await open(page, "/plans/new", undefined, { checkingPlan: true });
  await page.getByLabel("Message AIm").fill("I want to run 5 km");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await page.getByRole("button", { name: "Not yet" }).click();
  await page.getByRole("button", { name: "Build my plan" }).click();
  const card = page.getByRole("article", { name: "Plan preview" });
  await expect(card.getByText("Checking sources and safety…")).toBeVisible({ timeout: 30_000 });
  await expect(card.getByRole("button", { name: "Approve and add to calendar" })).toBeDisabled();
  await checkPhonePage(page, "plan card, checking");
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});

test("375 px: plan card with links, budget, picture and the 👎 form", async ({ page }) => {
  const { api, errors } = await open(page, "/plans/new");
  await page.getByLabel("Message AIm").fill("I want to run 5 km");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await page.getByRole("button", { name: "Not yet" }).click();
  await page.getByRole("button", { name: "Build my plan" }).click();
  const card = page.getByRole("article", { name: "Plan preview" });
  await expect(card.getByText("Running shoes")).toBeVisible({ timeout: 30_000 });
  await expect(card.getByRole("img", { name: "A runner on a path" })).toBeVisible();
  await checkPhonePage(page, "plan card");

  await card.getByRole("button", { name: "Not helpful" }).click();
  await expect(card.getByLabel("What was wrong? (optional)")).toBeVisible();
  await checkPhonePage(page, "plan card, 👎 form open");
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});

test("375 px: a goal saved with links and budget", async ({ page }) => {
  const { api, errors } = await open(page, "/plans/g1", ({ method, path }) => {
    if (method === "GET" && path === "/goals") return { json: [GOAL] };
    if (method === "GET" && path === "/goals/g1") return { json: GOAL };
    return undefined;
  });
  await expect(page.getByRole("heading", { name: "Upcoming sessions" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Food, transport and tickets")).toBeVisible();
  await expect(page.getByRole("button", { name: "Download PDF" })).toBeVisible();
  await checkPhonePage(page, "goal with links and budget");
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});

test("375 px: the reviewer queue with long items", async ({ page }) => {
  const { api, errors } = await open(
    page,
    "/operations",
    ({ method, path }) =>
      method === "GET" && path === "/admin/review-queue"
        ? { json: { run: "dayrun-2026-12-10", counts: { open: 2, escalated: 1, resolved: 0 }, items: REVIEW } }
        : undefined,
    { me: { roles: ["reviewer-aim"], is_reviewer: true } },
  );
  await expect(page.getByRole("heading", { name: /Review queue/ })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("User's note: wrong visa page")).toBeVisible();
  await checkPhonePage(page, "reviewer queue");
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});

test("375 px: Settings with quiet hours and the daily briefing on", async ({ page }) => {
  const { api, errors } = await open(page, "/you", undefined, {
    me: {
      preferences: {
        day_start: "08:00:00", day_end: "22:00:00", work_weekdays: [0, 1, 2, 3, 4], focus_level: "medium",
        max_sessions_per_day: 3, approval_mode: "ask", autonomy: "copilot", reminders_on: true, reminder_minutes: 30,
        deadline_days: 7, at_risk_alerts: true, quiet_start: "22:00", quiet_end: "07:00", briefing_email: true, briefing_hour: 7,
      },
    },
  });
  await expect(page.getByRole("button", { name: "Save" }).first()).toBeVisible();
  await page.getByText(/Reminder/).first().scrollIntoViewIfNeeded();
  await checkPhonePage(page, "settings with reminders");
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});
