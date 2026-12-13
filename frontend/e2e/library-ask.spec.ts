// library-ask.spec.ts — The Library's "Ask your files" box and "Ask about this file" button, in laptop Chromium
// (1280 px) and iPhone WebKit (390 px): Enter asks a new chat (ask_files on; one file's id when asked about
// one file), the cited answer shows, no sideways scroll, 44 px targets and axe clean (e2e/phoneChecks.ts).
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts, e2e/phoneChecks.ts.
import { expect, test } from "./test";
import { installFakeApi, type FakeRequest } from "./fakeApi";
import { checkPhonePage } from "./phoneChecks";

const GUIDE = {
  id: "d1",
  title: "AIm 10K Training Guide",
  filename: "AIm_10K_Training_Guide.pdf",
  page_count: 3,
  size_bytes: 1000,
  goal_id: null,
  chunk_count: 6,
  created_at: "2026-12-12T09:00:00Z",
  has_file: false,
};

test("ask the whole Library, then one file, and read the cited answers", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const asked: FakeRequest[] = [];
  const api = await installFakeApi(page, (request) => {
    if (request.method === "GET" && request.path === "/documents") return { json: [GUIDE] };
    if (request.method === "POST" && request.path === "/chat" && request.body?.ask_files) {
      asked.push(request);
      const text = request.body.document_ids.length
        ? "Usually 60-70 min [p. 3]."
        : "10 minutes: a 5 min brisk walk, then leg swings [AIm 10K Training Guide, p. 1].";
      return {
        sse: [
          { event: "message", data: { text } },
          { event: "done", data: { thread_id: "u1:t9", goal_id: null } },
        ],
      };
    }
    return undefined;
  });

  await page.goto("/library");
  const box = page.getByRole("textbox", { name: "Ask your files" });
  await box.fill("How long should my warm-up be?");
  await box.press("Enter");
  await expect(page.getByText("[AIm 10K Training Guide, p. 1]", { exact: false })).toBeVisible();
  expect(asked[0].body).toMatchObject({ thread_id: null, document_ids: [], ask_files: true });
  await checkPhonePage(page, "/library (answered)");

  await page.getByRole("button", { name: "Ask about this file: AIm 10K Training Guide" }).click();
  const one = page.getByRole("textbox", { name: "Ask about AIm 10K Training Guide" });
  await expect(one).toBeFocused();
  await one.fill("How long does a first 10K take?");
  await one.press("Enter");
  await expect(page.getByText("Usually 60-70 min [p. 3].")).toBeVisible();
  expect(asked[1].body).toMatchObject({ document_ids: ["d1"], ask_files: true });

  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});
