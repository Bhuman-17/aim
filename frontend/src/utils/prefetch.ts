// prefetch.ts — Makes page switches feel instant: hovering (or focusing, or touching) a link loads
// that page's code chunk and warms its main data in the React Query cache, so the click renders from
// cache while a fresh copy loads in the background (stale-while-revalidate).
// Each page is prefetched at most once a minute; failures are ignored (the page loads normally).
// Called by: components/layout/AppLayout.tsx (nav links).  Calls: pages/lazyPages.ts, api/*.
// Tested in: utils/prefetch.test.ts.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { documentsApi } from "../api/documentsApi";
import { goalsApi } from "../api/pilotApi";
import { progressApi } from "../api/progressApi";
import { PAGE_CHUNKS } from "../pages/lazyPages";

const AGAIN_AFTER_MS = 60_000;
const last = new Map<string, number>();

type Warm = (client: QueryClient) => Promise<unknown>;

const DATA: Record<string, Warm[]> = {
  "/": [(c) => c.prefetchQuery({ queryKey: ["goals"], queryFn: goalsApi.list }), (c) => c.prefetchQuery({ queryKey: ["progress"], queryFn: progressApi.get })],
  "/plans": [(c) => c.prefetchQuery({ queryKey: ["goals"], queryFn: goalsApi.list })],
  "/insights": [(c) => c.prefetchQuery({ queryKey: ["progress"], queryFn: progressApi.get })],
  "/library": [(c) => c.prefetchQuery({ queryKey: ["documents"], queryFn: documentsApi.list })],
};

export function prefetchPage(client: QueryClient, path: string, now = Date.now()): boolean {
  const before = last.get(path);
  if (before !== undefined && now - before < AGAIN_AFTER_MS) return false;
  last.set(path, now);
  PAGE_CHUNKS[path]?.().catch(() => undefined);
  for (const warm of DATA[path] ?? []) warm(client).catch(() => undefined);
  return true;
}

export function usePrefetch(): (path: string) => void {
  const client = useQueryClient();
  return useCallback((path: string) => void prefetchPage(client, path), [client]);
}

/** Tests only. */
export function resetPrefetch(): void {
  last.clear();
}
