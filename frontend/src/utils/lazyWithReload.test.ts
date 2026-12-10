// lazyWithReload.test.ts — A stale chunk reloads the app once; a second failure within a minute doesn't.
import { beforeEach, expect, test, vi } from "vitest";
import { RELOAD_KEY, reloadOnce } from "./lazyWithReload";

beforeEach(() => sessionStorage.clear());

test("reloads once, then not again within a minute, then again later", () => {
  const reload = vi.fn();
  expect(reloadOnce(1_000_000, reload)).toBe(true);
  expect(reload).toHaveBeenCalledTimes(1);
  expect(sessionStorage.getItem(RELOAD_KEY)).toBe("1000000");
  expect(reloadOnce(1_030_000, reload)).toBe(false); // the new build failed too: show the error instead
  expect(reload).toHaveBeenCalledTimes(1);
  expect(reloadOnce(1_070_000, reload)).toBe(true);
  expect(reload).toHaveBeenCalledTimes(2);
});
