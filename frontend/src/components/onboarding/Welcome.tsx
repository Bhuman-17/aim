// Welcome.tsx — First run: "What's your AIm?" with four example goals, and a 3-step tour of the v2 sections (Today, Plans, Calendar and Insights) and how AIm
// works (Chat -> Plan -> Calendar). Shown once per person on this device, after the consent screen and
// the name question; never to someone who already has goals. An example opens the Chat with that goal
// already sent (the same hand-over as the Home page: navigation state { message }); "Skip" goes straight to the app.
// Called by: components/common/ConsentGate.tsx.  Calls: hooks/usePilotData.ts (useGoals).
// Tested in: components/onboarding/Welcome.test.tsx, e2e/onboarding.spec.ts.
import { useEffect, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { useGoals } from "../../hooks/usePilotData";
import { AimMark } from "../brand/AimLogo";

export const welcomedKey = (userId: string) => `aim.welcomed.${userId}`;

export const EXAMPLE_GOALS = [
  "Crack GATE CSE by February",
  "Plan a Dubai family trip, 25–31 Dec",
  "Run 5 km in 8 weeks",
  "Plan my sister's wedding on 14 Feb",
];

export const TOUR = [
  {
    title: "1. Today: ask AIm anything",
    text: "Type a goal, a change to your day or a question about your files in the box at the top. AIm asks only what it needs.",
  },
  {
    title: "2. Plans: one place per goal",
    text: "Each plan keeps its own conversation, files and changes. Every step has a source; nothing is booked until you approve, and you can always undo.",
  },
  {
    title: "3. Calendar and Insights",
    text: "Sessions go into your free time. Insights shows plan vs actual, so you always know if you're on track.",
  },
];

export function needsWelcome(userId: string): boolean {
  try {
    return !localStorage.getItem(welcomedKey(userId));
  } catch {
    return false;
  }
}

export function WelcomeGate({ userId, children }: { userId: string; children: ReactNode }) {
  const [show, setShow] = useState(() => needsWelcome(userId));
  if (!show) return <>{children}</>;
  const done = () => {
    try {
      localStorage.setItem(welcomedKey(userId), new Date().toISOString());
    } catch {
      /* private mode: it shows again next time, that's all */
    }
    setShow(false);
  };
  return <FirstRun onDone={done} />;
}

/** Only a person with no goals yet gets the welcome; anyone else is marked welcomed and moves on. */
function FirstRun({ onDone }: { onDone: () => void }) {
  const goals = useGoals();
  const hasGoals = (goals.data?.length ?? 0) > 0;
  useEffect(() => {
    if (hasGoals) onDone();
  }, [hasGoals, onDone]);
  if (goals.isPending || hasGoals) return <p className="p-8 text-muted">Loading…</p>;
  return <Welcome onDone={onDone} />;
}

export function Welcome({ onDone }: { onDone: () => void }) {
  const navigate = useNavigate();
  const [step, setStep] = useState<number | null>(null); // null = the welcome, 0-2 = the tour
  const start = (goal?: string) => {
    onDone();
    if (goal) navigate(`/plans/new?new=${Date.now()}`, { state: { message: goal } });
    else navigate("/plans/new");
  };

  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <div className="flex w-full max-w-xl flex-col gap-5 rounded-2xl border border-border bg-surface p-5 sm:p-8">
        {step === null ? (
          <>
            <AimMark size={48} />
            <div>
              <h1 className="font-display text-2xl font-semibold">What's your AIm?</h1>
              <p className="mt-1 text-muted">
                Tell AIm a goal. It asks a few questions, builds a plan with a source for every step, and fits it into your week.
              </p>
            </div>
            <div role="group" aria-label="Example goals" className="flex flex-col gap-2 sm:grid sm:grid-cols-2">
              {EXAMPLE_GOALS.map((goal) => (
                <button
                  key={goal}
                  type="button"
                  onClick={() => start(goal)}
                  className="min-h-11 rounded-xl border border-border px-4 py-2 text-left text-sm hover:border-accent"
                >
                  {goal}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => setStep(0)} className="min-h-11 rounded-xl bg-accent px-5 font-semibold text-white">
                Show me how it works
              </button>
              <button type="button" onClick={() => start()} className="min-h-11 rounded-xl border border-border px-5">
                Skip
              </button>
            </div>
          </>
        ) : (
          <section aria-label="How AIm works" className="flex flex-col gap-4">
            <p className="text-xs uppercase tracking-wide text-muted">
              Step {step + 1} of {TOUR.length}
            </p>
            <h1 className="font-display text-2xl font-semibold">{TOUR[step].title}</h1>
            <p className="text-muted">{TOUR[step].text}</p>
            <div className="flex gap-1.5" aria-hidden="true">
              {TOUR.map((t, i) => (
                <span key={t.title} className={`h-1.5 w-8 rounded-full ${i <= step ? "bg-accent" : "bg-border"}`} />
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => setStep(step === 0 ? null : step - 1)} className="min-h-11 rounded-xl border border-border px-5">
                Back
              </button>
              {step < TOUR.length - 1 ? (
                <button type="button" onClick={() => setStep(step + 1)} className="min-h-11 rounded-xl bg-accent px-5 font-semibold text-white">
                  Next
                </button>
              ) : (
                <button type="button" onClick={() => start()} className="min-h-11 rounded-xl bg-accent px-5 font-semibold text-white">
                  Start planning
                </button>
              )}
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
