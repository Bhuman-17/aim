// WakeBanner.tsx — "Waking up the server…" while a request waits for a sleeping API to start.
// Called by: App.tsx (above everything, so it also shows during the first sign-in check).
// Calls: api/wake.ts (isWaking, subscribe).  Tested in: api/wake.test.ts.
// Polite, not alarming: the request is still on its way and nothing the user typed is lost.
import { useSyncExternalStore } from "react";
import { isWaking, subscribe } from "../../api/wake";

export function WakeBanner() {
  const waking = useSyncExternalStore(subscribe, isWaking, () => false);
  if (!waking) return null;
  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed inset-x-0 top-0 z-50 flex items-center justify-center gap-2 bg-accent-soft px-4 py-2 text-sm text-accent-ink shadow"
    >
      <span
        aria-hidden="true"
        className="h-2 w-2 animate-pulse rounded-full bg-accent motion-reduce:animate-none"
      />
      Waking up the server… This can take up to a minute after a quiet spell.
    </div>
  );
}
