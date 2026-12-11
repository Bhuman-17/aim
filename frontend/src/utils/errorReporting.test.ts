// errorReporting.test.ts — Sentry is off without a DSN, and the scrubber leaves no typed text, token or
// query string in what would be sent (D12).
import type { Breadcrumb, ErrorEvent } from "@sentry/react";
import { describe, expect, it } from "vitest";
import { REDACTED, initErrorReporting, scrubBreadcrumb, scrubEvent } from "./errorReporting";

const GOAL = "Plan my divorce from Ravi before March";

describe("errorReporting", () => {
  it("is off without a DSN", async () => {
    expect(await initErrorReporting("")).toBe(false);
    expect(await initErrorReporting(undefined)).toBe(false);
  });

  it("keeps the error type and page path, drops messages, user, extras and frame variables", () => {
    const event = {
      type: undefined,
      message: GOAL,
      request: { url: "https://aim.app/chat?new=1&ask=" + encodeURIComponent(GOAL), headers: { Authorization: "Bearer t" } },
      user: { email: "a@b.c" },
      extra: { goal: GOAL },
      exception: { values: [{ type: "TypeError", value: `cannot read ${GOAL}`, stacktrace: { frames: [{ function: "f", vars: { text: GOAL } }] } }] },
      breadcrumbs: [
        { category: "console", message: GOAL },
        { category: "ui.input", message: `input[value="${GOAL}"]` },
        { category: "fetch", data: { method: "POST", url: "https://api/chat?token=abc", status_code: 500, body: GOAL } },
      ],
    } as unknown as ErrorEvent;
    const out = scrubEvent(event);
    expect(out.request).toEqual({ url: "https://aim.app/chat" });
    expect(out.exception?.values?.[0]).toMatchObject({ type: "TypeError", value: REDACTED });
    expect(out.breadcrumbs).toHaveLength(2);
    const text = JSON.stringify(out);
    expect(text).not.toContain("Ravi");
    expect(text).not.toContain("token=abc");
    expect(text).not.toContain("Bearer");
    expect(text).not.toContain("a@b.c");
  });

  it("navigation breadcrumbs keep the path only", () => {
    const crumb = scrubBreadcrumb({ category: "navigation", data: { from: "/plans/new?ask=secret", to: "/goals#x" } } as Breadcrumb);
    expect(crumb?.data).toEqual({ from: `${window.location.origin}/plans/new`, to: `${window.location.origin}/goals` });
  });
});
