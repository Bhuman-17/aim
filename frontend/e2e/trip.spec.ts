// trip.spec.ts — A travel plan's Overview in a real browser (laptop Chromium + iPhone WebKit): the Leaflet
// map draws numbered day pins and a route with the © OpenStreetMap credit, Day by day shows the weather,
// the money line shows the rate's date; at 375 px it passes the phone checks (sizes, tap targets, axe).
// The map's background is answered here too (a tiny vector style, or a blank picture tile when the browser
// has no WebGL2), so nothing reaches openfreemap.org or openstreetmap.org.
// Called by: npm run e2e (playwright.config.ts).  Calls: e2e/fakeApi.ts, e2e/phoneChecks.ts.
import { expect, test, type Page } from "./test";
import type { Goal, Trip } from "../src/types/api";
import { installFakeApi } from "./fakeApi";
import { checkPhonePage } from "./phoneChecks";

const DEADLINE = new Date(Date.now() + 20 * 24 * 3_600_000).toISOString();
const day = (offset: number) => new Date(Date.now() + offset * 24 * 3_600_000).toISOString().slice(0, 10);
// A 1 x 1 transparent PNG for every map tile.
const TILE = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");

const GOAL: Goal = {
  id: "g1", space_id: "sp1", goal_type: null, domain: "travel", plan_shape: "itinerary", title: "Dubai luxury trip",
  deadline: DEADLINE, priority: "medium", importance: "normal", priority_score: 50, status: "planned",
  created_at: "2026-12-01T00:00:00Z", area: "travel",
  budget: { total_inr: 300000, per_person: false, lines: [{ label: "Hotel", percent: 100, amount_inr: 300000 }] },
};
const TRIP: Trip = {
  place: "Dubai", found: true, lat: 25.07, lon: 55.18,
  pins: [
    { n: 1, title: "Day 1: Arrive · Dubai Marina evening walk", place: "Dubai Marina", lat: 25.08, lon: 55.14 },
    { n: 2, title: "Day 2: Burj Khalifa at sunset", place: "Burj Khalifa", lat: 25.197, lon: 55.274 },
    { n: 3, title: "Day 3: Old Dubai, souks and abra ride", place: "Old Dubai", lat: 25.264, lon: 55.297 },
  ],
  days: [
    { position: 2, title: "Day 1: Arrive · Dubai Marina evening walk", date: day(3), weather: { max: 26, min: 19, rain: 0 } },
    { position: 3, title: "Day 2: Burj Khalifa at sunset", date: day(4), weather: { max: 27, min: 19, rain: 10 } },
    { position: 4, title: "Day 3: Old Dubai, souks and abra ride", date: day(5), weather: null },
  ],
  forecast_note: "The forecast appears about 16 days before each day.",
  money: { code: "AED", inr_per_unit: 25.196, date: day(-1), budget_inr: 300000, budget_local: 11907 },
};

const STYLE = { version: 8, sources: {}, layers: [{ id: "land", type: "background", paint: { "background-color": "#f2efe9" } }] };

async function openTrip(page: Page, styleWorks = true) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.route("https://tile.openstreetmap.org/**", (route) => route.fulfill({ contentType: "image/png", body: TILE }));
  await page.route("https://tiles.openfreemap.org/**", (route) =>
    styleWorks ? route.fulfill({ json: STYLE }) : route.fulfill({ status: 204, body: "" }),
  );
  const api = await installFakeApi(page, ({ method, path }) => {
    if (method === "GET" && path === "/goals") return { json: [GOAL] };
    if (method === "GET" && path === "/goals/g1") return { json: GOAL };
    if (method === "GET" && path === "/goals/g1/trip") return { json: TRIP };
    return undefined;
  });
  await page.goto("/plans/g1");
  await expect(page.getByRole("heading", { name: "Day by day" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("trip-map").locator(".aim-trip-pin")).toHaveCount(3, { timeout: 30_000 });
  return { api, errors };
}

test("a trip's map has numbered pins, a route and the OpenStreetMap credit", async ({ page }) => {
  const { api, errors } = await openTrip(page);
  const map = page.getByTestId("trip-map");
  await expect(map.locator(".aim-trip-pin").first()).toHaveText("1");
  await expect(map.locator(".leaflet-overlay-pane path")).toHaveCount(1); // the route
  await expect(map.locator(".leaflet-control-attribution")).toContainText("OpenStreetMap contributors");
  await expect(page.getByRole("link", { name: "OpenStreetMap contributors" })).toBeVisible();
  await expect(page.getByText("27° / 19° · 10% rain")).toBeVisible();
  await expect(page.getByText(/^1 AED = ₹25\.2 · /)).toBeVisible();
  await expect(page.getByText(/≈ AED 11,907/)).toBeVisible();
  expect(api.unknown).toEqual([]);
  expect(errors).toEqual([]);
});

test("without the English-label map the plain OpenStreetMap tiles still show", async ({ page }) => {
  await openTrip(page, false);
  await expect(page.getByTestId("trip-map").locator("img.leaflet-tile").first()).toBeAttached();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 375, height: 812 } });

  test("375 px and accessibility: a trip's Overview", async ({ page }) => {
    const { api, errors } = await openTrip(page);
    await checkPhonePage(page, "/plans/g1 (trip)");
    expect(api.unknown).toEqual([]);
    expect(errors).toEqual([]);
  });
});
