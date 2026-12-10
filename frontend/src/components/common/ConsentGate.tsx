// ConsentGate.tsx — Blocks the app until the user accepts the consent screen (docs/DISCLAIMERS.md §1),
// then asks once "What should AIm call you?" when the sign-in gave no usable name (NameStep; "Not now" is
// remembered on this device and the name can be set later on the You page), then the first-run welcome
// (onboarding/Welcome.tsx).
// Called by: App.tsx.  Calls: hooks/usePilotData (useMe, useAcceptTerms) → POST /me/accept-terms.
// Tested in: components/common/ConsentGate.test.tsx. The backend also refuses chat until accepted.
import { useState, type ReactNode } from "react";
import { CONSENT_BODY, CONSENT_BUTTON, CONSENT_TITLE } from "../../content/disclaimers";
import { useAcceptTerms, useMe } from "../../hooks/usePilotData";
import { AimMark } from "../brand/AimLogo";
import { NameForm } from "../account/NameForm";
import { WelcomeGate } from "../onboarding/Welcome";
import { LegalLinks } from "../../pages/LegalPage";

const skipKey = (userId: string) => `aim.name-skipped.${userId}`;

function NameStep({ userId, onDone }: { userId: string; onDone: () => void }) {
  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <section aria-labelledby="name-title" className="flex w-full max-w-md flex-col gap-4 rounded-2xl border border-border bg-surface p-6">
        <AimMark size={40} />
        <h1 id="name-title" className="text-2xl font-semibold">
          Welcome to AIm
        </h1>
        <NameForm onSaved={onDone} submitLabel="Continue" />
        <button
          type="button"
          onClick={() => {
            localStorage.setItem(skipKey(userId), "1");
            onDone();
          }}
          className="min-h-11 self-start rounded-xl px-2 text-sm text-muted underline"
        >
          Not now
        </button>
      </section>
    </main>
  );
}

export function ConsentGate({ children }: { children: ReactNode }) {
  const me = useMe();
  const accept = useAcceptTerms();
  const [nameDone, setNameDone] = useState(false);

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
  if (me.data.terms_accepted_at) {
    const askName = me.data.needs_name && !nameDone && !localStorage.getItem(skipKey(me.data.id));
    return askName ? (
      <NameStep userId={me.data.id} onDone={() => setNameDone(true)} />
    ) : (
      <WelcomeGate userId={me.data.id}>{children}</WelcomeGate>
    );
  }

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
        <p className="text-sm text-muted">
          By continuing you agree to the <a href="/legal/terms" className="underline">Terms of use</a> and the{" "}
          <a href="/legal/privacy" className="underline">Privacy policy</a>.
        </p>
        <LegalLinks className="text-sm text-muted" />
      </section>
    </main>
  );
}
