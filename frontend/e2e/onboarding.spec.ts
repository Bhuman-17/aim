// onboarding.spec.ts — First run on a phone (390 px) and a laptop (1280 px): the welcome with example goals,
// the 3-step tour, an example goal going straight into the Chat, and the friendly empty Goals screen.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts (no real backend or model).
import { expect, test, type Page } from "@playwright/test";
import { installFakeApi } from "./fakeApi";

async function noSidewaysScroll(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

test("the welcome tour walks chat, plan, calendar and then opens the Chat", async ({ page }) => {
  await installFakeApi(page, undefined, { welcome: true });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "What's your AIm?" })).toBeVisible();
  await expect(page.getByRole("group", { name: "Example goals" }).getByRole("button")).toHaveCount(4);
  await noSidewaysScroll(page);

  await page.getByRole("button", { name: "Show me how it works" }).click();
  for (const title of ["1. Today: ask AIm anything", "2. Plans: one place per goal", "3. Calendar and Insights"]) {
    await expect(page.getByRole("heading", { name: title })).toBeVisible();
    if (!title.startsWith("3")) await page.getByRole("button", { name: "Next" }).click();
  }
  await page.getByRole("button", { name: "Start planning" }).click();
  await expect(page).toHaveURL(/\/plans\/new/);
  await expect(page.getByRole("heading", { name: "New plan" })).toBeVisible({ timeout: 30_000 });

  // seen once: a reload goes straight into the app
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "What's your AIm?" })).toHaveCount(0);
});

test("an example goal is sent to the Chat, and the empty Plans screen says what to do", async ({ page }) => {
  const sent: string[] = [];
  await installFakeApi(
    page,
    (request) => {
      if (request.method === "POST" && request.path === "/chat") sent.push(JSON.stringify(request.body));
      return undefined;
    },
    { welcome: true },
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Run 5 km in 8 weeks" }).click();
  // The Chat is a lazy page: the dev server compiles it on first use (slow on WebKit), as in the other specs.
  await expect(page.getByText("Can you run 10 minutes without stopping?")).toBeVisible({ timeout: 30_000 });
  expect(sent.some((body) => body.includes("Run 5 km in 8 weeks"))).toBe(true);

  await page.goto("/plans");
  const empty = page.getByRole("region", { name: "No plans yet" });
  await expect(empty).toBeVisible();
  await expect(empty.getByRole("link", { name: "Tell AIm a goal" })).toHaveAttribute("href", /^\/plans\/new/);
  await noSidewaysScroll(page);
});
