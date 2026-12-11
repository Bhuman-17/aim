// speed.mjs — Speed numbers for the built app: first load (empty cache) and revisit (warm cache) of the
// main pages, on a plain connection and on a throttled phone-like one.
// Called by: a person, against `vite preview` + the local API (node scripts/speed.mjs [goalId]).
// Calls: Playwright (Chromium + CDP network throttling); the running app at WEB_URL.
// Tested in: not unit-tested (a measuring tool); numbers are recorded in docs/QA_STATUS.md.
import { chromium } from "@playwright/test";

const WEB = process.env.WEB_URL ?? "http://localhost:5173";
const goal = process.argv[2];
const PAGES = [
  ["Today", "/", "My life at a glance"],
  ["Calendar", "/calendar", null],
  ["Insights", "/insights", null],
  ["Chat", "/plans/new", null],
  ...(goal ? [["Plan", `/goals/${goal}`, null]] : []),
];
// Roughly "Fast 3G / slow 4G" with a mid-range phone CPU: 1.6 Mbps down, 150 ms RTT, CPU x4.
const PHONE = { offline: false, latency: 150, downloadThroughput: (1.6 * 1024 * 1024) / 8, uploadThroughput: (750 * 1024) / 8 };

async function measure(throttle) {
  const browser = await chromium.launch();
  const rows = [];
  for (const [name, path, text] of PAGES) {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: "en-IN", timezoneId: "Asia/Kolkata" });
    await context.addInitScript(() => localStorage.setItem("aim.welcomed.local", "speed"));
    const page = await context.newPage();
    if (throttle) {
      const cdp = await context.newCDPSession(page);
      await cdp.send("Network.emulateNetworkConditions", PHONE);
      await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
    }
    const visit = async () => {
      const t = Date.now();
      await page.goto(`${WEB}${path}`, { waitUntil: "domcontentloaded" });
      if (text) await page.getByText(text).first().waitFor({ timeout: 60_000 });
      else await page.locator("main").first().waitFor({ timeout: 60_000 });
      await page.waitForLoadState("networkidle", { timeout: 60_000 }).catch(() => {});
      const ready = (Date.now() - t) / 1000;
      const nav = await page.evaluate(() => {
        const n = performance.getEntriesByType("navigation")[0];
        const js = performance.getEntriesByType("resource").filter((r) => r.name.endsWith(".js"));
        const fcp = performance.getEntriesByName("first-contentful-paint")[0];
        return {
          fcp: fcp ? Math.round(fcp.startTime) : null,
          js_kb: Math.round(js.reduce((s, r) => s + (r.transferSize || 0), 0) / 1024),
          dcl: Math.round(n.domContentLoadedEventEnd),
        };
      });
      return { ready_s: ready, ...nav };
    };
    const first = await visit();
    const revisit = await visit();
    rows.push({ page: name, first, revisit });
    await context.close();
  }
  await browser.close();
  return rows;
}

for (const throttle of [false, true]) {
  console.log(throttle ? "\nPhone (1.6 Mbps, 150 ms, CPU x4)" : "Laptop (local, no throttling)");
  console.log("page       | first: ready  FCP    JS kB | revisit: ready  FCP   JS kB");
  for (const r of await measure(throttle)) {
    const f = r.first, v = r.revisit;
    console.log(
      `${r.page.padEnd(10)} | ${f.ready_s.toFixed(2).padStart(6)} s ${String(f.fcp).padStart(5)} ms ${String(f.js_kb).padStart(5)} | ${v.ready_s.toFixed(2).padStart(6)} s ${String(v.fcp).padStart(5)} ms ${String(v.js_kb).padStart(4)}`,
    );
  }
}
