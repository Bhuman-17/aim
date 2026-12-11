// errorReporting.ts — Browser errors to Sentry, only when VITE_SENTRY_DSN is set (empty = off, and the
// SDK is never even downloaded). Built so nothing a person typed, no token and no secret leaves the
// browser: sentry v11 collects a lot by default, so every data category is switched off, and a scrubber
// keeps only the page path, the error type and the stack trace (our code). Messages are replaced, since
// they can quote a goal or a chat line; breadcrumbs keep where the user went, never what they typed.
// Called by: main.tsx (initErrorReporting), components/common/ErrorBoundary.tsx (reportError).
// Calls: @sentry/react (dynamic import).  Tested in: utils/errorReporting.test.ts.
import type { Breadcrumb, ErrorEvent } from "@sentry/react";

export const REDACTED = "[redacted]";

type Sentry = typeof import("@sentry/react");
let sentry: Sentry | null = null;

const pathOnly = (url: string | undefined) => {
  if (!url) return url;
  try {
    const parsed = new URL(url, window.location.origin);
    return `${parsed.origin}${parsed.pathname}`;
  } catch {
    return url.split(/[?#]/, 1)[0];
  }
};

export function scrubEvent(event: ErrorEvent): ErrorEvent {
  if (event.request) event.request = { url: pathOnly(event.request.url) };
  delete event.user;
  delete event.extra;
  if (event.message) event.message = REDACTED;
  for (const value of event.exception?.values ?? []) {
    value.value = REDACTED;
    for (const frame of value.stacktrace?.frames ?? []) delete frame.vars;
  }
  if (event.breadcrumbs) {
    event.breadcrumbs = event.breadcrumbs.map(scrubBreadcrumb).filter((b): b is Breadcrumb => b !== null);
  }
  return event;
}

export function scrubBreadcrumb(crumb: Breadcrumb): Breadcrumb | null {
  if (crumb.category === "console") return null; // console lines can hold anything
  if (crumb.category === "navigation") {
    return { ...crumb, data: { from: pathOnly(crumb.data?.from), to: pathOnly(crumb.data?.to) } };
  }
  if (crumb.category === "fetch" || crumb.category === "xhr") {
    return { ...crumb, data: { method: crumb.data?.method, status_code: crumb.data?.status_code, url: pathOnly(crumb.data?.url) } };
  }
  return { ...crumb, message: crumb.message ? REDACTED : undefined, data: undefined };
}

export async function initErrorReporting(dsn: string | undefined = import.meta.env.VITE_SENTRY_DSN): Promise<boolean> {
  if (!dsn) return false;
  const module = await import("@sentry/react");
  module.init({
    dsn,
    environment: import.meta.env.MODE,
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpHeaders: { request: false, response: false },
      httpBodies: [],
      urlQueryParams: false,
      genAI: { inputs: false, outputs: false },
      databaseQueryData: false,
      queues: false,
      graphQL: { document: false, variables: false },
      stackFrameVariables: false,
    },
    maxBreadcrumbs: 30,
    beforeSend: scrubEvent,
    beforeBreadcrumb: scrubBreadcrumb,
  });
  sentry = module;
  return true;
}

/** From the ErrorBoundary: a component crash. Does nothing when Sentry is off. */
export function reportError(error: unknown): void {
  sentry?.captureException(error);
}
