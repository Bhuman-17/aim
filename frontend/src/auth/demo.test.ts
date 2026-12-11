// demo.test.ts — "Explore a demo": the landing button fetches a demo token and opens the app with a
// read-only banner; the token is kept for this tab only and expires; the API calls carry it;
// a demo that is switched off shows a calm message.
import { createElement } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

const future = () => new Date(Date.now() + 60 * 60 * 1000).toISOString();

beforeEach(() => {
  vi.stubEnv("VITE_DEMO_ENABLED", "true");
  vi.resetModules();
  sessionStorage.clear();
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

test("readDemo keeps a live token and drops an expired or broken one", async () => {
  const { DEMO_KEY, readDemo } = await import("./demo");
  sessionStorage.setItem(DEMO_KEY, JSON.stringify({ token: "t", expires_at: future() }));
  expect(readDemo()?.token).toBe("t");
  sessionStorage.setItem(DEMO_KEY, JSON.stringify({ token: "t", expires_at: "2020-01-01T00:00:00Z" }));
  expect(readDemo()).toBeNull();
  expect(sessionStorage.getItem(DEMO_KEY)).toBeNull();
  sessionStorage.setItem(DEMO_KEY, "{not json");
  expect(readDemo()).toBeNull();
});

test("Explore a demo opens the app read-only, and requests carry the demo token", async () => {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (String(url).endsWith("/public/demo")) {
      return new Response(JSON.stringify({ token: "demo-token", expires_at: future() }), { status: 200 });
    }
    return new Response(JSON.stringify({ seen: (init?.headers as Record<string, string>)?.Authorization }), { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  const { SignedOut } = await import("./AuthGate");
  const { apiRequest } = await import("../api/apiClient");

  render(createElement(SignedOut, { onSignIn: vi.fn(), onSignUp: vi.fn(), children: createElement("p", null, "The app") }));
  fireEvent.click(screen.getByRole("button", { name: "Explore a demo" }));

  expect(await screen.findByText("The app")).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Demo" })).toHaveTextContent("read-only sample account");
  expect(screen.getByRole("button", { name: "Sign up free" })).toBeInTheDocument();
  expect(await apiRequest<{ seen: string }>("/goals")).toEqual({ seen: "Bearer demo-token" });
});

test("a demo that is switched off shows a calm message", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ message: "Demo not found." }), { status: 404 })));
  const { SignedOut } = await import("./AuthGate");
  render(createElement(SignedOut, { onSignIn: vi.fn(), onSignUp: vi.fn(), children: createElement("p", null, "The app") }));
  fireEvent.click(screen.getByRole("button", { name: "Explore a demo" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The demo isn't available right now.");
  expect(screen.queryByText("The app")).toBeNull();
});

test("without VITE_DEMO_ENABLED the landing page has no demo button", async () => {
  vi.stubEnv("VITE_DEMO_ENABLED", "false");
  vi.resetModules();
  const { SignedOut } = await import("./AuthGate");
  render(createElement(SignedOut, { onSignIn: vi.fn(), onSignUp: vi.fn(), children: null }));
  expect(screen.queryByRole("button", { name: "Explore a demo" })).toBeNull();
  expect(screen.getByRole("link", { name: "See how it works" })).toBeInTheDocument();
});
