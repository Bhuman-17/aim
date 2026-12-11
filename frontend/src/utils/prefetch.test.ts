// prefetch.test.ts — Hover prefetch warms a page's data once a minute, never more.
import { QueryClient } from "@tanstack/react-query";
import { beforeEach, expect, test, vi } from "vitest";
import { goalsApi } from "../api/pilotApi";
import { prefetchPage, resetPrefetch } from "./prefetch";

beforeEach(() => {
  vi.restoreAllMocks();
  resetPrefetch();
});

test("the Plans data is fetched once, then served from cache", async () => {
  const list = vi.spyOn(goalsApi, "list").mockResolvedValue([]);
  const client = new QueryClient();
  expect(prefetchPage(client, "/plans", 1_000)).toBe(true);
  expect(prefetchPage(client, "/plans", 20_000)).toBe(false); // within a minute: nothing again
  await vi.waitFor(() => expect(client.getQueryData(["goals"])).toEqual([]));
  expect(list).toHaveBeenCalledTimes(1);
  expect(prefetchPage(client, "/plans", 70_000)).toBe(true);
});

test("an unknown page is harmless", () => {
  expect(prefetchPage(new QueryClient(), "/nowhere", 1)).toBe(true);
});
