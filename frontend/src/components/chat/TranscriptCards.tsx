// TranscriptCards.tsx — Earlier parts of a conversation, drawn read-only in the chat: a question card with
// the answers picked (and, on the last one, "Change my answers"), an earlier plan card (booked, changed or
// replaced; tap to see its steps), and a re-plan proposal summary.
// Called by: pages/ChatPage.tsx.  Calls: utils/chatTranscript.ts.  Tested in: pages/ChatPage.test.tsx.
import type { PlanChange, PlanPreview, Question } from "../../types/api";
import { answerLabel } from "../../utils/chatTranscript";

export function AnsweredCard({
  questions,
  answers,
  onChange,
  disabled,
}: {
  questions: Question[];
  answers: Record<string, string>;
  onChange?: () => void;
  disabled?: boolean;
}) {
  return (
    <section aria-label="Your answers" className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-4">
      <p className="text-xs font-semibold text-muted">Your answers</p>
      <dl className="flex flex-col gap-1.5 text-sm">
        {questions.map((q) => (
          <div key={q.id} className="flex flex-col sm:flex-row sm:gap-2">
            <dt className="text-muted">{q.text}</dt>
            <dd className="font-medium break-words">{answerLabel(q, answers[q.id])}</dd>
          </div>
        ))}
      </dl>
      {onChange && (
        <button
          type="button"
          disabled={disabled}
          onClick={onChange}
          className="min-h-11 self-start rounded-xl border border-border px-4 text-sm font-medium hover:border-accent disabled:opacity-50"
        >
          Change my answers
        </button>
      )}
    </section>
  );
}

const OUTCOME: Record<"booked" | "changed" | "earlier", { word: string; tone: string }> = {
  booked: { word: "Booked", tone: "bg-success-soft text-success-ink" },
  changed: { word: "Changed", tone: "bg-routine text-ink-soft" },
  earlier: { word: "Earlier version", tone: "bg-routine text-ink-soft" },
};

export function PastPlanCard({ plan, outcome }: { plan: PlanPreview; outcome: "booked" | "changed" | "earlier" }) {
  const o = OUTCOME[outcome];
  const steps = plan.steps ?? [];
  return (
    <details className="rounded-2xl border border-border bg-surface p-4">
      <summary className="flex min-h-11 cursor-pointer list-none flex-wrap items-center gap-2">
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${o.tone}`}>{o.word}</span>
        <span className="min-w-0 flex-1 font-semibold break-words">Plan: {plan.title}</span>
        <span className="text-xs text-muted">{steps.length} steps · show</span>
      </summary>
      {plan.summary && <p className="mt-2 text-sm text-ink-soft">{plan.summary}</p>}
      <ol className="mt-2 flex list-decimal flex-col gap-1 pl-5 text-sm">
        {steps.map((s) => (
          <li key={s.position} className="break-words">
            {s.title}
          </li>
        ))}
      </ol>
    </details>
  );
}

export function ReplanNote({ change }: { change: PlanChange }) {
  const moved = change.items?.length ?? 0;
  return (
    <p className="self-start rounded-2xl border border-border bg-surface px-4 py-2 text-sm text-ink-soft">
      Re-plan {change.status === "proposed" ? "proposed" : change.status}: {moved} {moved === 1 ? "session" : "sessions"} · {change.reason}
    </p>
  );
}
