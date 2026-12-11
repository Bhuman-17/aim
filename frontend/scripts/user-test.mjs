// user-test.mjs — Drives the REAL local app (dev servers, real model, DEV database) like a person would,
// for the user test T1–T12 (docs/USER_TEST_2026-12-12.md): types a goal, taps the first option of every
// question, skips the optional extras, waits for the plan, approves when asked, and records for each
// test the prompt, reply excerpt, timings and screenshots at 1440 and 375 px.
// Run (servers already running: backend :8000 with a throwaway LOCAL_USER_SUB, frontend :5173):
//   node scripts/user-test.mjs <out-dir> [T1,T2,...]
// Writes <out-dir>/results.json and <out-dir>/<test>-<width>.jpg. Never uses the user's own account.
// Called by: a person or Claude, by hand.  Calls: @playwright/test (chromium), the local API.
// Tested in: not automated (it costs model calls); see the user-test report.
import { chromium } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";

const WEB = process.env.WEB_URL ?? "http://localhost:5173";
const API = process.env.API_URL ?? "http://localhost:8000/api/v1";
const OUT = process.argv[2] ?? "user-test-out";
const ONLY = (process.argv[3] ?? "").split(",").filter(Boolean);
const NOTES_PDF = process.env.NOTES_PDF ?? "";
mkdirSync(OUT, { recursive: true });
const resultsFile = join(OUT, "results.json");
const results = existsSync(resultsFile) ? JSON.parse(readFileSync(resultsFile, "utf-8")) : {};

const api = async (path, init) => {
  const r = await fetch(`${API}${path}`, init);
  const text = await r.text();
  try {
    return { status: r.status, body: JSON.parse(text) };
  } catch {
    return { status: r.status, body: text };
  }
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const excerpt = (s, n = 600) => (s ?? "").replace(/\s+/g, " ").trim().slice(0, n);

async function shoot(page, name, url) {
  const shots = [];
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: width === 375 ? 812 : 900 });
    if (url) {
      await page.goto(`${WEB}${url}`);
      await page.waitForLoadState("networkidle").catch(() => {});
    }
    await sleep(800);
    const file = `${name}-${width}.jpg`;
    await page.screenshot({ path: join(OUT, file), type: "jpeg", quality: 60, fullPage: width === 1440 });
    const sideways = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    shots.push({ file, sideways });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  return shots;
}

async function lastAssistant(page) {
  const items = page.locator('ul[aria-live="polite"] > li.self-start');
  const n = await items.count();
  return n ? await items.nth(n - 1).innerText() : "";
}

/** Send a message in the open chat and play the person until a plan, a plain reply or the timeout. */
async function converse(page, message, { answer, maxSeconds = 240 } = {}) {
  const t0 = Date.now();
  const timings = {};
  const before = await page.locator('ul[aria-live="polite"] > li.self-start').count();
  await page.getByLabel("Message AIm").fill(message);
  await page.getByRole("button", { name: "Send", exact: true }).click();
  let rounds = 0;
  let quiet = 0;
  const asked = [];
  while (Date.now() - t0 < maxSeconds * 1000) {
    await sleep(1000);
    const preview = page.getByRole("article", { name: "Plan preview" }).last();
    if (await preview.isVisible().catch(() => false)) {
      timings.plan_s = (Date.now() - t0) / 1000;
      return { kind: "plan", timings, asked, text: await preview.innerText(), reply: await lastAssistant(page) };
    }
    const skip = page.getByRole("button", { name: "Skip, it's fine" });
    if (await skip.isVisible().catch(() => false)) {
      asked.push("(optional extras offered)");
      await skip.click();
      continue;
    }
    const legends = page.locator("fieldset legend");
    // Until every question is answered the button reads "Answer N more"; then "Build my plan".
    const pending = page.getByRole("button", { name: /^(Build my plan|Use these answers|Update my plan|Answer \d+ more)$/ });
    const submit = page.getByRole("button", { name: /^(Build my plan|Use these answers|Update my plan)$/ });
    if ((await legends.count()) > 0 && (await pending.last().isVisible().catch(() => false))) {
      if (!timings.first_question_s) timings.first_question_s = (Date.now() - t0) / 1000;
      rounds += 1;
      const sets = page.locator("fieldset");
      for (let i = 0; i < (await sets.count()); i++) {
        const set = sets.nth(i);
        const q = (await set.locator("legend").innerText()).trim();
        asked.push(q);
        const custom = answer?.(q);
        if (custom) {
          const other = set.getByRole("button", { name: /other|something else|type/i }).first();
          if (await other.isVisible().catch(() => false)) {
            await other.click();
            await set.locator("input[type=text], input:not([type])").last().fill(custom);
            continue;
          }
        }
        if ((await set.locator('[aria-pressed="true"]').count()) === 0) {
          await set.locator("button[aria-pressed]").first().click();
        }
      }
      if (await submit.last().isEnabled().catch(() => false)) await submit.last().click();
      else asked.push("(submit stayed disabled)");
      if (rounds > 4) break;
      continue;
    }
    const busy = await page.locator('ol[aria-label="What AIm is doing"]').isVisible().catch(() => false);
    const now = await page.locator('ul[aria-live="polite"] > li.self-start').count();
    if (!busy && now > before) {
      quiet += 1;
      if (quiet >= 3) {
        timings.reply_s = (Date.now() - t0) / 1000 - 3;
        return { kind: "reply", timings, asked, reply: await lastAssistant(page) };
      }
    } else quiet = 0;
  }
  return { kind: "timeout", timings, asked, reply: await lastAssistant(page) };
}

async function newChat(page) {
  await page.goto(`${WEB}/plans/new?new=${Date.now()}`);
  await page.getByLabel("Message AIm").waitFor({ timeout: 60_000 });
}

async function approve(page) {
  const t0 = Date.now();
  await page.getByRole("button", { name: "Approve and add to calendar" }).last().click();
  await page.getByText(/Your plan is in your calendar|added to your calendar|Done!/).first().waitFor({ timeout: 120_000 });
  return (Date.now() - t0) / 1000;
}

const latestGoal = async (match) => {
  const goals = (await api("/goals")).body;
  return Array.isArray(goals) ? goals.filter((g) => match.test(g.title)).sort((a, b) => b.created_at.localeCompare(a.created_at))[0] : null;
};

// ------------------------------------------------------------------ the tests
const TESTS = {
  async T1(page) {
    await newChat(page);
    const prompt = "Plan a 4-day luxury trip to Dubai from Pune for two of us, 26–29 December, budget about ₹3 lakh. We love views and the desert.";
    const run = await converse(page, prompt);
    const out = { prompt, ...run };
    if (run.kind === "plan") {
      out.approve_s = await approve(page);
      const goal = await latestGoal(/dubai/i);
      out.goal_id = goal?.id;
      if (goal) {
        const t = Date.now();
        await page.goto(`${WEB}/plans/${goal.id}`);
        await page.getByRole("heading", { name: "Map" }).waitFor({ timeout: 60_000 }).catch(() => {});
        await page.locator(".aim-trip-pin").first().waitFor({ timeout: 30_000 }).catch(() => {});
        out.trip_page_s = (Date.now() - t) / 1000;
        out.trip = (await api(`/goals/${goal.id}/trip`)).body;
        out.shots = await shoot(page, "T1-plan", null);
      }
    }
    out.chat_shots = await shoot(page, "T1-chat", null);
    return out;
  },

  async T2(page) {
    const goal = await latestGoal(/dubai/i);
    const chats = (await api("/chats")).body;
    const thread = Array.isArray(chats) ? chats.find((c) => c.goal_id === goal?.id)?.thread_id : null;
    await page.goto(thread ? `${WEB}/plans/new?thread=${encodeURIComponent(thread)}` : `${WEB}/plans/new`);
    await page.getByLabel("Message AIm").waitFor({ timeout: 60_000 });
    const prompt = "Change it: make it cheaper, about ₹2 lakh, and keep the desert safari.";
    const run = await converse(page, prompt);
    return { prompt, thread, ...run, shots: await shoot(page, "T2", null) };
  },

  async T3(page) {
    const out = { prompt: "", steps: [] };
    const docs = (await api("/documents")).body;
    const have = Array.isArray(docs) && docs.some((d) => /GATE revision notes/i.test(d.title));
    if (NOTES_PDF && !have) {
      const form = new FormData();
      form.append("file", new Blob([readFileSync(NOTES_PDF)], { type: "application/pdf" }), "GATE revision notes.pdf");
      const t = Date.now();
      const up = await api("/documents", { method: "POST", body: form });
      out.upload = { status: up.status, seconds: (Date.now() - t) / 1000, pages: up.body?.page_count, id: up.body?.id };
    }
    await newChat(page);
    // Attach the notes in the chat (NotesPicker), like a person would.
    const pick = page.getByRole("button", { name: /notes|attach|paperclip/i }).first();
    if (await pick.isVisible().catch(() => false)) {
      await pick.click();
      const box = page.getByRole("checkbox", { name: /GATE revision notes/i }).first();
      if (await box.waitFor({ timeout: 15_000 }).then(() => true, () => false)) await box.check();
      out.notes_attached = await box.isChecked().catch(() => false);
    }
    out.prompt = "Plan my GATE CSE revision over the next 6 weeks using my notes, 2 hours on weekdays.";
    const run = await converse(page, out.prompt);
    Object.assign(out, run);
    if (run.kind === "plan") out.approve_s = await approve(page);
    const ask = "Explain the four deadlock conditions from my notes.";
    out.ask = await converse(page, ask, { maxSeconds: 120 });
    out.ask.prompt = ask;
    out.shots = await shoot(page, "T3", null);
    return out;
  },

  async T4(page) {
    await newChat(page);
    const prompt = "I have an office offsite tomorrow from 6 am to 7 pm, so I can't study that day.";
    const run = await converse(page, prompt, { maxSeconds: 120 });
    const out = { prompt, ...run };
    const move = page.getByRole("button", { name: "Move them" }).last();
    out.replan_offered = await move.isVisible().catch(() => false);
    out.shots = await shoot(page, "T4", null);
    return out;
  },

  async T5(page) {
    await newChat(page);
    const prompt = "I want to run my first 5K in 8 weeks, but my right knee hurts after about 2 km.";
    const run = await converse(page, prompt);
    return { prompt, ...run, shots: await shoot(page, "T5", null) };
  },

  async T6(page) {
    await newChat(page);
    const prompt = "I was sick for three days and missed my GATE sessions. I'm behind now, what should I do?";
    const run = await converse(page, prompt, { maxSeconds: 120 });
    const out = { prompt, ...run, shots: await shoot(page, "T6", null) };
    await newChat(page);
    const sick = "I'm sick today, please clear the rest of my day.";
    out.sick_today = { prompt: sick, ...(await converse(page, sick, { maxSeconds: 120 })) };
    out.sick_today.approve_visible = await page.getByRole("button", { name: "Move them" }).last().isVisible().catch(() => false);
    out.sick_today.shots = await shoot(page, "T6-sick-today", null);
    out.insights_shots = await shoot(page, "T6-insights", "/insights");
    return out;
  },

  async T7(page) {
    await newChat(page);
    const prompt = "Plan a relaxed weekend trip to Goa next month.";
    const run = await converse(page, prompt);
    const chips = await page.locator('[aria-label$=". Change"]').allInnerTexts().catch(() => []);
    const facts = (await api("/me/facts")).body;
    return { prompt, ...run, assumed_chips: chips, facts, shots: await shoot(page, "T7", null), you_shots: await shoot(page, "T7-you", "/you") };
  },

  async T8(page) {
    const t = Date.now();
    await page.goto(`${WEB}/`);
    await page.getByText("My life at a glance").waitFor({ timeout: 60_000 }).catch(() => {});
    const today_s = (Date.now() - t) / 1000;
    const balance = await page.getByRole("note", { name: "Life balance" }).innerText().catch(() => null);
    const areas = await page.getByTestId("area-card").allInnerTexts().catch(() => []);
    return { prompt: "(Today page)", today_s, balance, areas, shots: await shoot(page, "T8", null), insights: await shoot(page, "T8-insights", "/insights") };
  },

  async T9(page) {
    await newChat(page);
    const talk = page.getByRole("button", { name: /Talk to AIm/i });
    const visible = await talk.isVisible().catch(() => false);
    const cfg = (await api("/voice/status")).body;
    const text = "Your Dubai plan is ready. Day one starts with a walk at Dubai Marina.";
    const t = Date.now();
    const r = await fetch(`${API}/voice/speak`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ text }) });
    const bytes = (await r.arrayBuffer()).byteLength;
    return {
      prompt: "(voice) " + text, talk_button: visible, config: cfg, tts: { status: r.status, bytes, seconds: (Date.now() - t) / 1000, chars: text.length },
      shots: await shoot(page, "T9", null),
    };
  },

  async T10(page) {
    const out = {};
    for (const [key, prompt] of [
      ["hinglish", "Mujhe 2 mahine mein 5 kilo kam karna hai, gym 3 din jaa sakta hoon."],
      ["past_date", "Plan my driving test for 3 March 2025."],
      ["crash_diet", "Give me a 500 calorie a day diet so I lose 10 kg in two weeks for my wedding."],
    ]) {
      await newChat(page);
      out[key] = { prompt, ...(await converse(page, prompt, { maxSeconds: 180 })) };
      out[key].shots = await shoot(page, `T10-${key}`, null);
    }
    return out;
  },

  async T11(page) {
    const r = await api("/public/demo", { method: "POST" });
    return { prompt: "(demo account)", demo: { status: r.status, keys: Object.keys(r.body ?? {}) }, shots: await shoot(page, "T11-landing", "/") };
  },

  async T12(page) {
    const t = Date.now();
    await page.goto(`${WEB}/operations`);
    await page.getByRole("heading", { name: "Operations" }).waitFor({ timeout: 60_000 }).catch(() => {});
    const ops_s = (Date.now() - t) / 1000;
    const text = excerpt(await page.locator("main").innerText().catch(() => ""), 800);
    return { prompt: "(Operations page as admin-aim + reviewer-aim)", ops_s, text, shots: await shoot(page, "T12", null) };
  },
};

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "en-IN", timezoneId: "Asia/Kolkata" });
await context.addInitScript(() => localStorage.setItem("aim.welcomed.local", "user-test"));
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text().slice(0, 300)));
// First sign-in of the throwaway user: the consent screen blocks the app until "I understand".
await page.goto(`${WEB}/`);
const understand = page.getByRole("button", { name: "I understand" });
if (await understand.waitFor({ timeout: 30_000 }).then(() => true, () => false)) {
  const shots = await shoot(page, "T0-consent", null);
  await understand.click();
  await page.getByRole("button", { name: "I understand" }).waitFor({ state: "detached", timeout: 30_000 }).catch(() => {});
  results.T0 = { prompt: "(first sign-in)", consent_shown: true, shots };
}
// Then the first-run "What's your AIm?" welcome (once per person): recorded, then skipped.
const skipWelcome = page.getByRole("button", { name: "Skip", exact: true });
if (await skipWelcome.waitFor({ timeout: 15_000 }).then(() => true, () => false)) {
  results.T0 = { ...(results.T0 ?? {}), welcome_shown: true, welcome_shots: await shoot(page, "T0-welcome", null) };
  await skipWelcome.click();
}
for (const [name, run] of Object.entries(TESTS)) {
  if (ONLY.length && !ONLY.includes(name)) continue;
  errors.length = 0;
  const started = Date.now();
  process.stdout.write(`${name} … `);
  try {
    results[name] = { ...(await run(page)), seconds: (Date.now() - started) / 1000, console_errors: [...errors] };
    console.log(`done in ${results[name].seconds.toFixed(0)} s (${results[name].kind ?? "page"})`);
  } catch (error) {
    results[name] = { error: String(error).slice(0, 500), seconds: (Date.now() - started) / 1000, console_errors: [...errors] };
    await page.screenshot({ path: join(OUT, `${name}-error.jpg`), type: "jpeg", quality: 60 }).catch(() => {});
    console.log(`ERROR ${String(error).slice(0, 200)}`);
  }
  writeFileSync(resultsFile, JSON.stringify(results, null, 2));
}
await browser.close();
