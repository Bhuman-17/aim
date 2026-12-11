// registerServiceWorker.test.ts — The service worker is registered only in production builds and
// only where the browser supports it.
import { afterEach, expect, test, vi } from "vitest";
import { registerServiceWorker } from "./registerServiceWorker";

afterEach(() => vi.unstubAllGlobals());

test("not in development", () => {
  expect(registerServiceWorker(false)).toBe(false);
});

test("in production it registers /sw.js after load", () => {
  const register = vi.fn(() => Promise.resolve());
  vi.stubGlobal("navigator", { serviceWorker: { register } });
  expect(registerServiceWorker(true)).toBe(true);
  window.dispatchEvent(new Event("load"));
  expect(register).toHaveBeenCalledWith("/sw.js");
});

test("a browser without service workers is left alone", () => {
  vi.stubGlobal("navigator", {});
  expect(registerServiceWorker(true)).toBe(false);
});
