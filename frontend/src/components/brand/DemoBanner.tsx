// DemoBanner.tsx — The strip shown on every page while someone explores the read-only demo.
// Called by: auth/AuthGate.tsx.  Calls: auth/demo.ts (leaveDemo).
// Tested in: auth/demo.test.ts (through AuthGate), e2e at 375 / 1280 px by hand.
import { leaveDemo } from "../../auth/demo";

export function DemoBanner({ onSignUp }: { onSignUp: () => void }) {
  return (
    <div
      role="region"
      aria-label="Demo"
      className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-accent-soft px-4 py-2 text-center text-sm text-accent-ink"
    >
      <span>
        <strong>Demo:</strong> a read-only sample account. Look around; nothing you do here is saved.
      </span>
      <span className="flex gap-2">
        <button type="button" onClick={onSignUp} className="min-h-11 rounded-lg bg-accent px-3 font-semibold text-white">
          Sign up free
        </button>
        <button type="button" onClick={leaveDemo} className="min-h-11 rounded-lg border border-border-strong px-3 font-semibold">
          Leave demo
        </button>
      </span>
    </div>
  );
}
