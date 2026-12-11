// fakeApi.ts — A small in-memory stand-in for the AIm API, used by the e2e tests through page.route.
// Called by: e2e/*.spec.ts.  Tested in: itself (the specs fail on any call it doesn't know).
// It plays one story: a chat question round, a plan preview, booking (two sessions, the first one
// happening NOW), "Busy now" that clashes with it, a re-plan that moves it to tomorrow, and Undo.
// Shapes follow src/types/api.ts; nothing here is clever, it only has to be predictable.
// A spec can add its own routes with `extra` (asked first): see teams-notes-progress.spec.ts, and change
// the signed-in user with `options.me` (e.g. a reviewer: phone-states.spec.ts).
import type { Page, Route } from "@playwright/test";
import type { CalendarItem, ChatEvent, Me, PlanChange, PlanPreview } from "../src/types/api";

const MIN = 60_000;
const iso = (d: Date) => d.toISOString();

export interface FakeApi {
  /** Calls the fake didn't recognise (the test asserts this stays empty). */
  unknown: string[];
  /** Every call as "METHOD /path", in order. */
  calls: string[];
}

/** One request as a spec's extra handler sees it. Return a Reply to answer, or undefined to fall through. */
export interface FakeRequest {
  method: string;
  path: string;
  body: any; // eslint-disable-line @typescript-eslint/no-explicit-any -- whatever the app sent
  raw: Buffer | null; // the raw body (Chromium only: WebKit doesn't expose multipart bodies)
  contentType: string;
}
export interface Reply {
  status?: number;
  json?: unknown;
  sse?: ChatEvent[];
}
export type ExtraHandler = (request: FakeRequest) => Reply | undefined;

export interface FakeOptions {
  me?: Partial<Me>;
  /** Show the first-run welcome (onboarding/Welcome.tsx). Off by default: other specs start in the app. */
  welcome?: boolean;
  /** Stop at the plan shown while the Critic checks it (checking: true, Approve waits). */
  checkingPlan?: boolean;
}

export async function installFakeApi(page: Page, extra?: ExtraHandler, options: FakeOptions = {}): Promise<FakeApi> {
  const now = new Date();
  now.setSeconds(0, 0);
  const midnight = new Date(now);
  midnight.setHours(0, 0, 0, 0);
  // Happening now (so "Busy now" clashes), and never before today's column (runs just after midnight).
  const sessionStart = new Date(Math.max(now.getTime() - 15 * MIN, midnight.getTime()));
  // Ends by 23:59 so it stays one block in one day column (a session crossing midnight is drawn twice).
  const lastMinute = new Date(midnight.getTime() + (24 * 60 - 1) * MIN);
  const sessionEnd = new Date(Math.min(sessionStart.getTime() + 90 * MIN, lastMinute.getTime()));
  const movedStart = new Date(sessionStart.getTime() + 24 * 60 * MIN);
  const movedEnd = new Date(sessionEnd.getTime() + 24 * 60 * MIN);
  const secondStart = new Date(sessionStart.getTime() + 48 * 60 * MIN);

  const state = { booked: false, sessionAt: [sessionStart, sessionEnd], events: [] as CalendarItem[], change: null as PlanChange | null };
  const api: FakeApi = { unknown: [], calls: [] };
  if (!options.welcome) await page.addInitScript(() => localStorage.setItem("aim.welcomed.u1", "e2e"));

  const me: Me = {
    id: "u1",
    display_name: "E2E Tester",
    email: "e2e@example.com",
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    terms_accepted_at: "2026-12-01T00:00:00Z",
    spaces: [{ id: "sp1", kind: "personal", name: "Personal" }],
    preferences: {
      day_start: "00:00:00",
      day_end: "23:59:00",
      work_weekdays: [0, 1, 2, 3, 4, 5, 6],
      focus_level: "medium",
      max_sessions_per_day: 3,
      approval_mode: "ask",
      autonomy: "copilot",
      reminders_on: true,
      reminder_minutes: 15,
      deadline_days: 3,
      at_risk_alerts: true,
      quiet_start: null,
      quiet_end: null,
      briefing_email: false,
      briefing_hour: 7,
    },
    ...options.me,
  };

  const plan: PlanPreview = {
    title: "Run 5 km",
    domain: "fitness",
    plan_shape: "routine",
    summary: "Three easy runs a week, a little longer each week.",
    steps: [
      { position: 1, title: "Easy walk-run", description: "Walk 2, run 1, repeat.", est_minutes: 90, optional: false, source_ref: { kind: "url", url: "https://example.org/c25k", title: "Couch to 5K guide" }, latest_by: null },
      { position: 2, title: "Longer runs", description: "Run 5, walk 1.", est_minutes: 90, optional: false, source_ref: { kind: "url", url: "https://example.org/c25k", title: "Couch to 5K guide" }, latest_by: null },
    ],
    sessions: [
      { step_position: 1, title: "Easy walk-run", starts_at: iso(sessionStart), ends_at: iso(sessionEnd) },
      { step_position: 2, title: "Longer runs", starts_at: iso(secondStart), ends_at: iso(new Date(secondStart.getTime() + 90 * MIN)) },
    ],
    fits: true,
    needed_minutes: 180,
    available_minutes: 900,
    leftover_minutes: 0,
    options: [],
    ends_on: iso(new Date(now.getTime() + 14 * 24 * 60 * MIN)),
    care_area: "health",
    care_note: "Start gently and stop if anything hurts.",
    disclaimer: "AI-generated plan. It may be wrong; you decide what to do.",
    flags: [],
    links: [
      { kind: "resource", label: "Couch to 5K: week-by-week guide with a long name", url: "https://example.org/c25k", source: "template" },
      { kind: "tickets", label: "Local parkrun", url: "https://example.org/parkrun", source: "search: parkrun near me" },
    ],
    budget: {
      total_inr: 6000,
      per_person: false,
      lines: [
        { label: "Running shoes", percent: 70, amount_inr: 4200 },
        { label: "Socks and a cap", percent: 30, amount_inr: 1800 },
      ],
    },
    image: { url: "/illustrations/fitness.svg", alt: "A runner on a path", source: "illustration", credit_name: null, credit_url: null, fallback_url: null },
  };

  const items = (): CalendarItem[] => {
    if (!state.booked) return [...state.events];
    const session = (id: string, title: string, a: Date, b: Date): CalendarItem => ({
      item_type: "work_session", id, title, starts_at: iso(a), ends_at: iso(b), kind: "flexible", status: "planned", recurring: false, is_pinned: false,
    });
    return [
      session("s1", "Easy walk-run", state.sessionAt[0], state.sessionAt[1]),
      session("s2", "Longer runs", secondStart, new Date(secondStart.getTime() + 90 * MIN)),
      ...state.events,
    ];
  };

  const json = (route: Route, body: unknown, status = 200) =>
    route.fulfill({ status, contentType: "application/json", headers: cors, body: JSON.stringify(body) });
  const sse = (route: Route, events: ChatEvent[]) =>
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      headers: cors,
      body: events.map((e) => `event: ${e.event}\ndata: ${JSON.stringify(e.data)}\n\n`).join(""),
    });

  await page.route("http://api.e2e.test/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const method = request.method();
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    api.calls.push(`${method} ${path}`);
    const raw = request.postDataBuffer();
    const contentType = request.headers()["content-type"] ?? "";
    const isJson = contentType.includes("application/json");
    const body = isJson ? request.postDataJSON() : null;

    const reply = extra?.({ method, path, body, raw, contentType });
    if (reply) return reply.sse ? sse(route, reply.sse) : json(route, reply.json ?? null, reply.status ?? 200);

    if (method === "GET" && path === "/me") return json(route, me);
    if (method === "GET" && path === "/documents") return json(route, []);
    if (method === "GET" && path === "/goals") return json(route, []);
    if (method === "GET" && path === "/calendar") return json(route, items());
    if (method === "GET" && path === "/calendar/free-slots") return json(route, []);
    if (method === "GET" && path === "/me/facts") return json(route, []);
    if (method === "GET" && /^\/goals\/[^/]+\/steps$/.test(path)) return json(route, []);
    if (method === "GET" && path === "/me/notifications") return json(route, { unread: 0, items: [] });
    if (method === "GET" && path === "/voice/status") {
      // voice is off unless a spec turns it on (like ELEVENLABS_ENABLED=false by default)
      return json(route, { enabled: false, can_speak: false, auto_speak: false, stt_model: "scribe_v2_realtime", chars_left_today: 0 });
    }
    if (method === "GET" && path === "/chats") {
      const at = iso(now);
      return json(route, state.booked ? [{ thread_id: "u1:t1", title: "Run 5 km", title_source: "auto", goal_id: "g1", created_at: at, updated_at: at }] : []);
    }
    if (method === "GET" && path === "/progress") return json(route, { goals: [], weeks: [] });

    if (method === "POST" && path === "/chat") {
      return sse(route, [
        { event: "status", data: { step: "Checking your request" } },
        {
          event: "questions",
          data: {
            round: 1,
            questions: [
              { id: "level", text: "Can you run 10 minutes without stopping?", kind: "choice", allow_free_text: false, options: [{ label: "Not yet", value: "no" }, { label: "Yes", value: "yes" }] },
            ],
          },
        },
        { event: "done", data: { thread_id: "u1:t1", goal_id: null } },
      ]);
    }
    if (method === "POST" && path === "/chat/u1%3At1/resume") {
      if (body?.answers) {
        const shown = options.checkingPlan ? { ...plan, checking: true } : plan;
        return sse(route, [{ event: "plan", data: shown }, { event: "done", data: { thread_id: "u1:t1", goal_id: null } }]);
      }
      if (body?.approve) {
        state.booked = true;
        return sse(route, [
          { event: "message", data: { text: "Done! Your plan is in your calendar." } },
          { event: "done", data: { thread_id: "u1:t1", goal_id: "g1" } },
        ]);
      }
    }
    if (method === "GET" && path === "/chat/u1%3At1") {
      return json(route, { thread_id: "u1:t1", lines: [], questions: null, round: 0, plan: null, goal_id: state.booked ? "g1" : null });
    }

    if (method === "POST" && path === "/events") {
      const event: CalendarItem = {
        item_type: "event", id: `e${state.events.length + 1}`, title: body.title, starts_at: body.starts_at, ends_at: body.ends_at,
        kind: "fixed", status: null, recurring: false, is_pinned: false,
      };
      state.events.push(event);
      const clashes = state.booked && new Date(body.starts_at) < state.sessionAt[1] && new Date(body.ends_at) > state.sessionAt[0];
      state.change = clashes
        ? {
            id: "c1",
            status: "proposed",
            reason: `“${body.title}” clashed with your plan`,
            items: [
              {
                session_id: "s1", title: "Easy walk-run", action: "move",
                before: { starts_at: iso(sessionStart), ends_at: iso(sessionEnd) }, kept: null,
                new: [{ starts_at: iso(movedStart), ends_at: iso(movedEnd) }], minutes_done: 0, unplaced_minutes: 0,
              },
            ],
            fits: true,
            leftover_minutes: 0,
          }
        : null;
      return json(route, { event: { id: event.id, space_id: "sp1", title: event.title, starts_at: event.starts_at, ends_at: event.ends_at, kind: "fixed", recurrence: null, source: "manual" }, clashes: [], plan_change: state.change }, 201);
    }
    if (method === "POST" && path === "/plan-changes/c1/approve" && state.change) {
      state.sessionAt = [movedStart, movedEnd];
      state.change = { ...state.change, status: "applied" };
      return json(route, state.change);
    }
    if (method === "POST" && path === "/plan-changes/c1/undo" && state.change) {
      state.sessionAt = [sessionStart, sessionEnd];
      state.change = { ...state.change, status: "undone" };
      return json(route, state.change);
    }

    // The plan page's Changes tab: no edits or re-plans yet.
    if (method === "GET" && /^\/goals\/[^/]+\/(revisions|replans)$/.test(path)) return json(route, []);
    // Trip extras (map, weather, money): none unless a spec gives a trip (e2e/trip.spec.ts).
    if (method === "GET" && /^\/goals\/[^/]+\/trip$/.test(path)) return json(route, null);

    api.unknown.push(`${method} ${path}`);
    return json(route, { code: "not_found", message: `The fake API doesn't know ${method} ${path}` }, 404);
  });
  return api;
}

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "*",
  "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
};
