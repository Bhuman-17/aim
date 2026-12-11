// legal.spec.ts — The four legal pages open without signing in, say they are a template, name every
// provider, pass the phone checks at 375 px, and are linked from the You page and the consent screen.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts, e2e/phoneChecks.ts.
import { expect, test } from "@playwright/test";
import { installFakeApi } from "./fakeApi";
import { checkPhonePage } from "./phoneChecks";

const PAGES = [
  ["privacy", "Privacy policy"],
  ["terms", "Terms of use"],
  ["ai-disclaimer", "AI disclaimer"],
  ["contact", "Contact and support"],
] as const;

test.describe("at 375 px", () => {
  test.use({ viewport: { width: 375, height: 740 } });
  for (const [slug, title] of PAGES) {
    test(`/legal/${slug} is public and phone-ready`, async ({ page }) => {
      const errors: string[] = [];
      page.on("pageerror", (e) => errors.push(e.message));
      let apiCalls = 0;
      await page.route(/\/api\/v1\//, (route) => {
        if (route.request().url().endsWith("/public/contact")) {
          return route.fulfill({ json: { support_email: "help@aim.example" } }); // public, no login
        }
        apiCalls++;
        return route.fulfill({ status: 401, body: "{}" });
      });
      await page.goto(`/legal/${slug}`);
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await expect(page.getByRole("note")).toHaveText("Template, review before relying on it legally.");
      if (slug === "contact") await expect(page.getByRole("link", { name: "help@aim.example" })).toBeVisible();
      await checkPhonePage(page, `/legal/${slug}`);
      expect(apiCalls).toBe(0); // no sign-in, no account calls
      expect(errors).toEqual([]);
    });
  }
});

test("the privacy policy names every provider", async ({ page }) => {
  await page.goto("/legal/privacy");
  // the first visit to a cold dev server can take a while to compile the page
  await expect(page.getByRole("heading", { level: 1, name: "Privacy policy" })).toBeVisible({ timeout: 30_000 });
  for (const name of ["OpenAI", "Auth0", "Neon", "Cloudflare R2", "Langfuse", "ElevenLabs", "Tavily", "Exa", "Unsplash"]) {
    await expect(page.getByRole("main")).toContainText(name);
  }
});

test("the You page links to the legal pages", async ({ page }) => {
  await installFakeApi(page);
  await page.goto("/settings");
  const about = page.getByRole("region", { name: "About AIm" });
  await about.getByRole("link", { name: "Privacy policy" }).click();
  await expect(page).toHaveURL(/\/legal\/privacy$/);
  await expect(page.getByRole("heading", { level: 1, name: "Privacy policy" })).toBeVisible();
  await page.getByRole("link", { name: "Back to AIm" }).click();
  await expect(page.getByRole("navigation", { name: /Main|Tabs/ })).toBeVisible();
});

test("the consent screen links to the Terms and Privacy policy", async ({ page }) => {
  await installFakeApi(page, undefined, { me: { terms_accepted_at: null } });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "I understand" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Terms of use" }).first()).toHaveAttribute("href", "/legal/terms");
  await expect(page.getByRole("link", { name: "Privacy policy" }).first()).toHaveAttribute("href", "/legal/privacy");
});
