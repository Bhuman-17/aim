// main-flow.spec.ts — The main flow end to end in a real browser (laptop Chromium + iPhone WebKit):
// plan a goal in the chat → answer a question → plan preview (disclaimer above the button) → add to
// calendar → the session shows in the calendar → "Busy now" clashes with it → "Move them" → Undo.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts (no real backend or model).
import { expect, test } from "@playwright/test";
import { PLAN_PREVIEW_LINE } from "../src/content/disclaimers";
import { installFakeApi } from "./fakeApi";

test("plan → approve → Busy now → Move them → Undo", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  const api = await installFakeApi(page);

  // 1. Plan a goal in the chat.
  await page.goto("/plans/new");
  await page.getByLabel("Message AIm").fill("I want to run 5 km");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText("Can you run 10 minutes without stopping?")).toBeVisible();
  await page.getByRole("button", { name: "Not yet" }).click();
  await page.getByRole("button", { name: "Build my plan" }).click();

  // 2. The preview: the AI-generated line directly above "Approve and add to calendar"; then approve.
  const card = page.getByRole("article", { name: "Plan preview" });
  await expect(card.getByText("Run 5 km")).toBeVisible();
  await expect(card.getByText("Start gently and stop if anything hurts.")).toBeVisible();
  const line = card.getByText(PLAN_PREVIEW_LINE) // the fixed text from docs/DISCLAIMERS.md;
  const add = card.getByRole("button", { name: "Approve and add to calendar" });
  const [lineBox, addBox] = [await line.boundingBox(), await add.boundingBox()];
  expect(lineBox && addBox && lineBox.y < addBox.y).toBeTruthy();
  await add.click();
  await expect(page.getByText("Done! Your plan is in your calendar.")).toBeVisible();

  // 3. The calendar shows the session happening now.
  await page.goto("/calendar");
  // The Calendar page is lazy-loaded (App.tsx); in dev mode Vite compiles FullCalendar on the first
  // visit, which can take a while on a busy machine. Wait for the grid itself, then check as before.
  await expect(page.locator(".fc-timegrid-body")).toBeVisible({ timeout: 30_000 });
  const session = page.locator(".fc-event", { hasText: "Easy walk-run" });
  await expect(session).toHaveCount(1);
  // Which day column the session sits in (FullCalendar marks each column with data-date).
  const day = () => session.evaluate((el) => el.closest("[data-date]")?.getAttribute("data-date") ?? null);
  const before = await day();
  expect(before).not.toBeNull();

  // 4. "Busy now" clashes with it: the re-plan card proposes moving it; "Move them" applies it.
  await page.getByRole("button", { name: "Busy now 30m" }).click();
  const replan = page.getByRole("region", { name: "Re-plan" });
  await expect(replan.getByText("clashed with your plan")).toBeVisible();
  await expect(replan.getByText("Easy walk-run")).toBeVisible();
  await replan.getByRole("button", { name: "Move them" }).click();
  await expect(replan.getByRole("button", { name: "Undo" })).toBeVisible();
  await expect.poll(day).not.toBe(before); // moved to tomorrow's column

  // 5. Undo puts it back where it was.
  await replan.getByRole("button", { name: "Undo" }).click();
  await expect.poll(day).toBe(before);

  expect(api.calls).toEqual(
    expect.arrayContaining(["POST /chat", "POST /events", "POST /plan-changes/c1/approve", "POST /plan-changes/c1/undo"]),
  );
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
  // No sideways scrolling on either device.
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
});
