// wake.test.ts — Cold starts with a mocked fetch: a warm server is untouched, a sleeping one is waited
// for (banner on, then off) and the request goes through; a change is never sent twice; after the
// time limit a plain error; a slow chat answer on a warm server shows no banner.
import { createElement } from "react";
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { WakeBanner } from "../components/common/WakeBanner";
import { API_URL } from "./config";
import { UNREACHABLE, WAKE, fetchWithWakeup, isWaking } from "./wake";

const HEALTH = `${API_URL}/health`;
const GOALS = `${API_URL}/goals`;
const ok = (body = "{}") => new Response(body, { status: 200 });
const asleep = () => Promise.reject(new TypeError("Failed to fetch"));
const later = <T>(ms: number, value: () => Promise<T>) =>
  new Promise<T>((r) => setTimeout(() => r(value()), ms));

let fetchMock: ReturnType<typeof vi.fn>;
const saved = { ...WAKE };

beforeEach(() => {
  Object.assign(WAKE, {
    slowMs: 30,
    probeMs: 50,
    maxMs: 3_000,
    delaysMs: [5, 10, 20],
  });
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(async () => {
  await new Promise((r) => setTimeout(r, 150)); // let any stray probe finish against the mock, not the network
  Object.assign(WAKE, saved);
  vi.unstubAllGlobals();
});

/** health answers false `downFor` times, then true; other URLs follow `route`. */
function server(
  downFor: number,
  route: (url: string, init?: RequestInit) => Promise<Response>,
) {
  let healthCalls = 0;
  fetchMock.mockImplementation((url: string, init?: RequestInit) => {
    if (url === HEALTH)
      return healthCalls++ < downFor ? asleep() : Promise.resolve(ok());
    return route(url, init);
  });
  return () => healthCalls;
}

test("a warm server: one request, no probe, no banner", async () => {
  server(0, () => Promise.resolve(ok('{"a":1}')));
  const response = await fetchWithWakeup(GOALS);
  expect(await response.json()).toEqual({ a: 1 });
  expect(fetchMock).toHaveBeenCalledTimes(1);
  expect(isWaking()).toBe(false);
});

test("a sleeping server: the banner shows, /health is polled, then the request goes through", async () => {
  render(createElement(WakeBanner));
  let goalCalls = 0;
  server(3, () =>
    goalCalls++ === 0 ? asleep() : Promise.resolve(ok('{"woke":true}')),
  );
  const pending = fetchWithWakeup(GOALS);
  expect(
    await screen.findByRole("status", {}, { timeout: 3_000 }),
  ).toHaveTextContent("Waking up the server…");
  let response!: Response;
  await act(async () => {
    response = await pending; // the banner hides inside act
  });
  expect(await response.json()).toEqual({ woke: true });
  expect(goalCalls).toBe(2);
  expect(isWaking()).toBe(false);
  expect(screen.queryByRole("status")).toBeNull();
});

test("the proxy's 502 while starting counts as asleep, for a change too (it never reached the app)", async () => {
  const sent: string[] = [];
  server(2, (_url, init) => {
    sent.push(String(init?.body));
    return Promise.resolve(
      sent.length === 1
        ? new Response("", { status: 502 })
        : ok('{"saved":true}'),
    );
  });
  const response = await fetchWithWakeup(GOALS, {
    method: "POST",
    body: "hello",
  });
  expect(await response.json()).toEqual({ saved: true });
  expect(sent).toEqual(["hello", "hello"]);
});

test("a change that failed while the server was up is not sent again", async () => {
  let posts = 0;
  server(0, () => {
    posts++;
    return asleep();
  });
  await expect(
    fetchWithWakeup(GOALS, { method: "POST", body: "hello" }),
  ).rejects.toBeInstanceOf(TypeError);
  expect(posts).toBe(1);
  expect(isWaking()).toBe(false);
});

test("after the time limit: a plain error, and the banner goes away", async () => {
  WAKE.maxMs = 1_000; // ~30 probes at 5-20 ms; room for timers that fire late when the whole suite runs in parallel
  const health = server(1_000, () => asleep());
  await expect(fetchWithWakeup(GOALS)).rejects.toThrow(UNREACHABLE);
  expect(health()).toBeGreaterThan(3); // it kept trying with backoff
  expect(isWaking()).toBe(false);
});

test("a slow answer from a warm server (a model thinking) shows no banner", async () => {
  server(0, () => later(80, () => Promise.resolve(ok())));
  await fetchWithWakeup(GOALS, { method: "POST" });
  expect(fetchMock.mock.calls.filter(([url]) => url === HEALTH).length).toBe(1); // one quick probe
  expect(isWaking()).toBe(false);
});

test("a slow answer while the host holds the request to wake: banner until it arrives", async () => {
  render(createElement(WakeBanner));
  // The host holds the request until we release it, so the banner check never races the answer.
  let release: () => void = () => {};
  server(1_000, () => new Promise<Response>((r) => (release = () => r(ok()))));
  const pending = fetchWithWakeup(GOALS);
  expect(
    await screen.findByRole("status", {}, { timeout: 3_000 }),
  ).toBeInTheDocument();
  await act(async () => {
    release();
    await pending;
  });
  expect(screen.queryByRole("status")).toBeNull();
});

test("an aborted request is passed straight on", async () => {
  server(0, () => Promise.reject(new DOMException("aborted", "AbortError")));
  await expect(fetchWithWakeup(GOALS)).rejects.toMatchObject({
    name: "AbortError",
  });
  expect(fetchMock).toHaveBeenCalledTimes(1);
});
