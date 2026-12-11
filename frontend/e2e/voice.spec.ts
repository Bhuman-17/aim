// voice.spec.ts — The "Talk to AIm" microphone shows only when the backend says voice is on
// (ELEVENLABS_ENABLED), is a 44 px target next to Send, and keeps the composer on one line at phone width.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts (no real backend or ElevenLabs).
import { expect, test } from "@playwright/test";
import { installFakeApi } from "./fakeApi";

test("no microphone when voice is off", async ({ page }) => {
  await installFakeApi(page);
  await page.goto("/plans/new");
  await expect(page.getByLabel("Message AIm")).toBeVisible();
  await expect(page.getByRole("button", { name: "Talk to AIm" })).toHaveCount(0);
});

test("the microphone shows when voice is on, at a 44 px tap size, without sideways scroll", async ({ page }) => {
  await installFakeApi(page, (r) =>
    r.method === "GET" && r.path === "/voice/status"
      ? { json: { enabled: true, can_speak: true, auto_speak: false, stt_model: "scribe_v2_realtime", chars_left_today: 2000 } }
      : undefined,
  );
  await page.goto("/plans/new");
  const mic = page.getByRole("button", { name: "Talk to AIm" });
  await expect(mic).toBeVisible({ timeout: 30_000 }); // its code loads on demand
  const box = await mic.boundingBox();
  expect(box && box.width >= 44 && box.height >= 44).toBeTruthy();
  const sideways = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(sideways).toBe(false);
});
