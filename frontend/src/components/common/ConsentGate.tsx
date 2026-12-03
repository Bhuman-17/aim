// ConsentGate.tsx — Blocks the app until the user accepts the consent screen (docs/DISCLAIMERS.md §1).
// Called by: App.tsx.  Calls: hooks/usePilotData (useMe, useAcceptTerms) → POST /me/accept-terms.
// Tested in: components/common/ConsentGate.test.tsx. The backend also refuses chat until accepted.
import type { ReactNode } from "react";
import { CONSENT_BODY, CONSENT_BUTTON, CONSENT_TITLE } from "../../content/disclaimers";
import { useAcceptTerms, useMe } from "../../hooks/usePilotData";
import { AimMark } from "../brand/AimLogo";

export function ConsentGate({ children }: { children: ReactNode }) {
  const me = useMe();
  const accept = useAcceptTerms();

  if (me.isLoading) return <p className="p-8 text-muted">Loading…</p>;
  if (me.isError || !me.data) {
    return (
      <div role="alert" className="p-8">
        <p>AIm couldn't load your account. Is the server running?</p>
        <button className="mt-3 min-h-11 rounded-xl border border-border px-4" onClick={() => me.refetch()}>
          Try again
        </button>
      </div>
    );
  }
  if (me.data.terms_accepted_at) return <>{children}</>;

  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <section
        aria-labelledby="consent-title"
        className="flex w-full max-w-md flex-col gap-4 rounded-2xl border border-border bg-surface p-6"
      >
        <AimMark size={40} />
        <h1 id="consent-title" className="text-2xl font-semibold">
          {CONSENT_TITLE}
        </h1>
        {CONSENT_BODY.map((p) => (
          <p key={p} className="text-muted">
            {p}
          </p>
        ))}
        {accept.isError && <p role="alert" className="text-sm text-care-ink">That didn't save. Please try again.</p>}
        <button
          disabled={accept.isPending}
          onClick={() => accept.mutate()}
          className="min-h-11 rounded-xl bg-accent px-5 font-medium text-white disabled:opacity-50"
        >
          {CONSENT_BUTTON}
        </button>
      </section>
    </main>
  );
}
