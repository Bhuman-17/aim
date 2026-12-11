// lighthouse.mjs — Lighthouse (mobile) on the landing page, Home and Chat of a production build, with
// the e2e fake API (e2e/fakeApi.ts) served over HTTP on the build's API port, so the scores measure the
// app and not the network or a database. (Playwright's request interception does not reach the tab
// Lighthouse opens, so the fake API runs as a tiny local server instead.)
// Called by: a person, by hand (see "How to run" below).  Calls: Lighthouse, Playwright's Chromium,
// e2e/fakeApi.ts.  Writes: a score table on stdout and lighthouse-<page>.json next to the reports dir.
// Tested in: (a measuring tool; the scores are in docs/QA_STATUS.md).
//
// How to run (Lighthouse is not a project dependency, so nothing is added to package.json):
//   npm i --no-save lighthouse@12
//   npx vite build --outDir ../.lh/app --emptyOutDir
//   VITE_AUTH_MODE=auth0 VITE_AUTH0_DOMAIN=x.invalid VITE_AUTH0_CLIENT_ID=x VITE_AUTH0_AUDIENCE=https://x.invalid \
//     npx vite build --outDir ../.lh/landing --emptyOutDir        (landing only shows when signed out)
//   npx vite preview --outDir ../.lh/app --port 4181 --strictPort &
//   npx vite preview --outDir ../.lh/landing --port 4182 --strictPort &
//   node scripts/lighthouse.mjs http://localhost:4182/ http://localhost:4181/
// Env: LIGHTHOUSE_MODULE = path to lighthouse/core/index.js when it is installed elsewhere;
//      FAKE_API_PORT = the port in the build's VITE_API_URL (default 8000; nothing else may use it).
import { chromium } from "@playwright/test";
import { mkdtempSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { installFakeApi } from "../e2e/fakeApi.ts";

const [landingBase, appBase, outDir = "."] = process.argv.slice(2);
if (!landingBase || !appBase) {
  console.error("usage: node scripts/lighthouse.mjs <landing build URL> <app build URL> [report dir]");
  process.exit(2);
}
const modulePath = process.env.LIGHTHOUSE_MODULE;
const { default: lighthouse } = await import(modulePath ? pathToFileURL(modulePath).href : "lighthouse");

const PORT = 9333;
const PAGES = [
  ["landing", new URL("/", landingBase).href],
  ["home", new URL("/", appBase).href],
  ["chat", new URL("/chat", appBase).href],
];
const CATEGORIES = ["performance", "accessibility", "best-practices", "seo"];

/** The fake API as a real HTTP server: fakeApi.ts registers its handler on this page-like object. */
async function serveFakeApi(port) {
  let handler = null;
  const initScripts = [];
  await installFakeApi({ route: async (_pattern, h) => (handler = h), addInitScript: async (f) => initScripts.push(f) });
  const server = createServer((req, res) => {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => {
      const buf = chunks.length ? Buffer.concat(chunks) : null;
      const route = {
        request: () => ({
          url: () => `http://localhost:${port}${req.url}`,
          method: () => req.method,
          headers: () => Object.fromEntries(Object.entries(req.headers).map(([k, v]) => [k, String(v)])),
          postDataBuffer: () => buf,
          postDataJSON: () => (buf ? JSON.parse(buf.toString("utf8")) : null),
        }),
        fulfill: async ({ status = 200, headers = {}, contentType, body = "" }) => {
          res.writeHead(status, { ...headers, ...(contentType ? { "content-type": contentType } : {}) });
          res.end(body);
        },
        continue: async () => res.writeHead(404).end(),
        fallback: async () => res.writeHead(404).end(),
      };
      Promise.resolve(handler(route)).catch(() => res.writeHead(500).end());
    });
  });
  await new Promise((resolve) => server.listen(port, resolve));
  return server;
}

const api = await serveFakeApi(Number(process.env.FAKE_API_PORT ?? 8000));
const context = await chromium.launchPersistentContext(mkdtempSync(join(tmpdir(), "aim-lh-")), {
  headless: true,
  args: [`--remote-debugging-port=${PORT}`],
});
{
  // The fake user has already seen the first-run welcome (as in the e2e tests).
  const page = await context.newPage();
  await page.goto(appBase);
  await page.evaluate(() => localStorage.setItem("aim.welcomed.u1", "lighthouse"));
  await page.close();
}
const rows = [];
try {
  for (const [name, url] of PAGES) {
    const result = await lighthouse(url, {
      port: PORT,
      output: "json",
      logLevel: "error",
      onlyCategories: CATEGORIES,
      disableStorageReset: true, // keep the fake session's "already welcomed" flag
    });
    const lhr = result.lhr;
    writeFileSync(join(outDir, `lighthouse-${name}.json`), result.report);
    const scores = Object.fromEntries(CATEGORIES.map((c) => [c, Math.round((lhr.categories[c]?.score ?? 0) * 100)]));
    const failing = Object.values(lhr.audits)
      .filter((a) => a.score !== null && a.score < 0.9 && a.scoreDisplayMode !== "informative" && a.scoreDisplayMode !== "manual")
      .map((a) => `${a.id} (${a.displayValue ?? Math.round((a.score ?? 0) * 100)})`);
    rows.push({ name, ...scores, lcp: lhr.audits["largest-contentful-paint"]?.displayValue, failing });
  }
} finally {
  await context.close();
  api.close();
}
for (const r of rows) {
  console.log(`${r.name.padEnd(8)} perf ${r.performance}  a11y ${r.accessibility}  best ${r["best-practices"]}  seo ${r.seo}  LCP ${r.lcp}`);
  console.log(`         below 90: ${r.failing.join(", ") || "none"}`);
}
