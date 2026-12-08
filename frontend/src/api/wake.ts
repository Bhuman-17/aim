// wake.ts — Cold starts: the free API host sleeps after 15 quiet minutes and needs about a minute to
// wake. Every API call goes through fetchWithWakeup, which waits for the server instead of failing.
// Called by: api/apiClient.ts, api/chatApi.ts, api/documentsApi.ts; components/common/WakeBanner.tsx
// (subscribe / isWaking).  Calls: fetch (the request, and GET /health to see if the server answers).
// Tested in: api/wake.test.ts.
//
// How it decides:
//  * A request still waiting after WAKE.slowMs: ask /health. No quick answer -> show "Waking up the
//    server…" until the request finishes (the host holds requests while it wakes). A warm server
//    answers /health at once, so a slow chat answer never shows the banner.
//  * The request fails to connect, or the host's proxy answers 502/503/504: if /health doesn't answer
//    either, the server is asleep -> show the banner, poll /health with backoff (WAKE.delaysMs) for up
//    to WAKE.maxMs (~90 s), then send the request once more. Nothing the user typed is lost: the
//    caller is simply still waiting.
//  * A change (POST, PATCH, DELETE) is sent again ONLY if the server was really down; if /health answers
//    at once, the original failure is returned as it is, so a message is never sent twice.
//  * After WAKE.maxMs without an answer, a plain "isn't answering" error, shown like any other.
import { API_URL } from "./config";

export const WAKE = {
  slowMs: 3_000,
  probeMs: 2_500,
  maxMs: 90_000,
  delaysMs: [1_000, 2_000, 4_000, 8_000, 15_000],
};

export const UNREACHABLE =
  "AIm's server isn't answering. Please try again in a minute.";
const PROXY_ERRORS = new Set([502, 503, 504]);

let waiting = 0;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((listener) => listener());

/** For useSyncExternalStore: is any request waiting for the server to wake up? */
export const isWaking = (): boolean => waiting > 0;
export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const sleep = (ms: number) =>
  new Promise<void>((resolve) => setTimeout(resolve, ms));

async function serverAnswers(): Promise<boolean> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), WAKE.probeMs);
  try {
    const response = await fetch(`${API_URL}/health`, {
      signal: controller.signal,
      cache: "no-store",
    });
    return response.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function waitForServer(): Promise<boolean> {
  const started = Date.now();
  for (let attempt = 0; Date.now() - started < WAKE.maxMs; attempt++) {
    if (await serverAnswers()) return true;
    const left = WAKE.maxMs - (Date.now() - started);
    await sleep(
      Math.max(
        0,
        Math.min(
          WAKE.delaysMs[Math.min(attempt, WAKE.delaysMs.length - 1)],
          left,
        ),
      ),
    );
  }
  return false;
}

/** fetch() that rides out a cold start (see the top of this file). An AbortError is passed straight on. */
export async function fetchWithWakeup(
  url: string,
  init: RequestInit = {},
): Promise<Response> {
  let shown = false;
  let pending = true;
  const show = () => {
    if (shown) return;
    shown = true;
    waiting += 1;
    emit();
  };
  const slow = setTimeout(() => {
    void serverAnswers().then((up) => {
      if (!up && pending) show();
    });
  }, WAKE.slowMs);

  try {
    let first: Response | null = null;
    let failure: unknown = null;
    try {
      first = await fetch(url, init);
    } catch (error) {
      if (!(error instanceof TypeError)) throw error; // aborted by the user, or a real bug
      failure = error;
    }
    pending = false;
    clearTimeout(slow);
    if (first && !PROXY_ERRORS.has(first.status)) return first;

    const isRead = (init.method ?? "GET").toUpperCase() === "GET";
    const asleep = !(await serverAnswers());
    if (!asleep && !isRead) {
      if (first) return first; // the server is up: report its answer, never send a change twice
      throw failure;
    }
    if (asleep) {
      show();
      if (!(await waitForServer())) throw new Error(UNREACHABLE);
    }
    return await fetch(url, init);
  } finally {
    pending = false;
    clearTimeout(slow);
    if (shown) {
      waiting -= 1;
      emit();
    }
  }
}
