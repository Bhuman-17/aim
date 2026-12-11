// teams-notes-progress.spec.ts — Three more flows end to end in a real browser (laptop Chromium + iPhone
// WebKit), each against e2e/fakeApi.ts with a few routes of its own (no real backend, model or email):
//   1. create a team, open it, share a goal with it;
//   2. upload a PDF in the chat, ask about it, see a [p. N] citation in the answer;
//   3. the Progress page loads with its charts (and each chart's table for screen readers).
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts.
import { expect, test, type Page } from "@playwright/test";
import type { Goal, GoalProgress, NoteDocument, TeamDetail } from "../src/types/api";
import { installFakeApi, type FakeApi } from "./fakeApi";

function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

async function expectClean(page: Page, api: FakeApi, errors: string[]) {
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
}

const DEADLINE = new Date(Date.now() + 30 * 24 * 3_600_000).toISOString();

test("create a team and share a goal with it", async ({ page }) => {
  const errors = watchErrors(page);
  const goal: Goal = {
    id: "g1", space_id: "sp1", goal_type: null, domain: "fitness", plan_shape: "routine", title: "Run 5 km",
    deadline: DEADLINE, priority: "medium", importance: "normal", priority_score: 50, status: "planned",
    created_at: "2026-12-01T00:00:00Z",
  };
  const state = { team: null as TeamDetail | null };
  const api = await installFakeApi(page, ({ method, path, body }) => {
    if (method === "GET" && path === "/goals") return { json: [goal] };
    if (method === "GET" && path === "/teams") {
      return { json: state.team ? [{ id: "t1", name: state.team.name, role: "owner", member_count: 1 }] : [] };
    }
    if (method === "POST" && path === "/teams") {
      state.team = {
        id: "t1", name: body.name, my_role: "owner", invitations: [], goals: [], workload: [],
        members: [{ user_id: "u1", name: "E2E Tester", email: "e2e@example.com", role: "owner", is_me: true }],
      };
      return { status: 201, json: { id: "t1", name: body.name, role: "owner", member_count: 1 } };
    }
    if (method === "GET" && path === "/teams/t1" && state.team) return { json: state.team };
    if (method === "GET" && path === "/teams/t1/free-slots") return { json: [] };
    if (method === "POST" && path === "/teams/t1/goals" && state.team && body.goal_id === "g1") {
      goal.space_id = "t1";
      const shared = {
        id: "g1", title: goal.title, deadline: goal.deadline, status: "planned", shared_by: "u1",
        steps: [{ id: "s1", position: 1, title: "Easy walk-run", est_minutes: 90, assignee_id: null }],
      };
      state.team = { ...state.team, goals: [shared] };
      return { status: 201, json: shared };
    }
    return undefined;
  }, { me: { teams_enabled: true } }); // Teams are hidden in v2 unless the server switches them on

  await page.goto("/teams");
  await page.getByLabel("Team name").fill("Running club");
  await page.getByRole("button", { name: "Create team" }).click();
  await expect(page).toHaveURL(/\/teams\/t1$/);
  // The Team page is lazy-loaded (Recharts): the first visit compiles it in dev mode.
  await expect(page.getByRole("heading", { name: "Running club" })).toBeVisible({ timeout: 30_000 });

  await page.getByLabel("Goal to share").selectOption({ label: "Run 5 km" });
  await page.getByRole("button", { name: "Share with team" }).click();
  await expect(page.getByLabel("Who does Easy walk-run")).toBeVisible();
  await expect(page.getByRole("heading", { name: /Run 5 km/ })).toBeVisible();
  // Shared now, so it is no longer offered for sharing.
  await expect(page.getByLabel("Goal to share")).toHaveCount(0);

  expect(api.calls).toEqual(expect.arrayContaining(["POST /teams", "POST /teams/t1/goals"]));
  await expectClean(page, api, errors);
});

test("upload a PDF, ask about it and see a page citation", async ({ page }) => {
  const errors = watchErrors(page);
  const docs: NoteDocument[] = [];
  const asked: unknown[] = [];
  const api = await installFakeApi(page, ({ method, path, body, raw, contentType }) => {
    if (method === "GET" && path === "/documents") return { json: docs };
    if (method === "POST" && path === "/documents") {
      expect(contentType).toContain("multipart/form-data"); // sent as a file upload
      // The file part, by name (WebKit hands tests the part headers but not the file's bytes).
      expect(raw?.toString("latin1")).toContain('filename="physics.pdf"');
      const doc: NoteDocument = {
        id: "d1", title: "Physics notes", filename: "physics.pdf", page_count: 3, size_bytes: raw?.length ?? 0,
        goal_id: null, chunk_count: 4, created_at: new Date().toISOString(),
      };
      docs.push(doc);
      return { status: 201, json: doc };
    }
    if (method === "POST" && path === "/chat") {
      asked.push(body);
      return {
        sse: [
          { event: "message", data: { text: "Ohm's law: the current through a resistor is V / R [p. 3]." } },
          { event: "done", data: { thread_id: "u1:t2", goal_id: null } },
        ],
      };
    }
    if (method === "GET" && path === "/chat/u1%3At2") {
      return { json: { thread_id: "u1:t2", lines: [], questions: null, round: 0, plan: null, goal_id: null } };
    }
    return undefined;
  });

  await page.goto("/plans/new");
  await page.getByRole("button", { name: /^Notes/ }).click();
  await page.getByLabel("Upload a PDF").setInputFiles({
    name: "physics.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4\n% a tiny stand-in, the fake API doesn't read it\n%%EOF\n"),
  });
  // Uploaded and attached to the next message.
  await expect(page.getByRole("button", { name: "Detach Physics notes" })).toBeVisible();

  await page.getByLabel("Message AIm").fill("Explain Ohm's law from my notes");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText(/V \/ R \[p\. 3\]/)).toBeVisible();
  expect(asked).toEqual([expect.objectContaining({ message: "Explain Ohm's law from my notes", document_ids: ["d1"] })]);

  await expectClean(page, api, errors);
});

test("the Progress page loads with its charts", async ({ page }) => {
  const errors = watchErrors(page);
  const day = (offset: number) => new Date(Date.now() + offset * 24 * 3_600_000).toISOString().slice(0, 10);
  const progress: GoalProgress = {
    goal_id: "g1", title: "Run 5 km", domain: "fitness", plan_shape: "routine", deadline: DEADLINE,
    total_minutes: 600, done_minutes: 200, left_minutes: 400, percent: 33, due_minutes: 300, pace: "behind",
    sessions_done: 3, sessions_missed: 1, sessions_left: 5, next_session: new Date(Date.now() + 3_600_000).toISOString(),
    burndown: [
      { day: day(-7), ideal: 600, actual: 600 },
      { day: day(0), ideal: 450, actual: 400 },
      { day: day(23), ideal: 0, actual: null },
    ],
    weeks: [
      { week_start: day(-7), planned: 300, actual: 200 },
      { week_start: day(0), planned: 300, actual: 0 },
    ],
    steps: [
      { position: 1, title: "Easy walk-run", est_minutes: 120, done_minutes: 120, percent: 100 },
      { position: 2, title: "Longer runs", est_minutes: 480, done_minutes: 80, percent: 16 },
    ],
  };
  const api = await installFakeApi(page, ({ method, path }) =>
    method === "GET" && path === "/progress" ? { json: { goals: [progress], weeks: progress.weeks } } : undefined,
  );

  await page.goto("/insights");
  await expect(page.getByRole("heading", { name: "Insights", level: 1 })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("33%")).toBeVisible();
  for (const name of ["Work left", "Planned vs done"]) {
    const chart = page.getByRole("region", { name });
    // The Progress page is lazy-loaded with Recharts: wait for the drawn chart, then its data table.
    await expect(chart.locator("svg.recharts-surface")).toBeVisible({ timeout: 30_000 });
    await chart.getByText("Show as table").click();
    await expect(chart.getByRole("row").first()).toBeVisible();
    expect(await chart.getByRole("row").count()).toBeGreaterThan(1);
  }
  await expect(page.getByRole("progressbar", { name: "Longer runs" })).toHaveAttribute("aria-valuenow", "16");

  await expectClean(page, api, errors);
});
