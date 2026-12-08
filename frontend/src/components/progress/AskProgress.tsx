// AskProgress.tsx — "Ask about your progress": a question box answered by the Insights agent.
// Called by: pages/DashboardPage.tsx.  Calls: hooks/useProgress.ts (POST /progress/ask).
// Tested in: pages/DashboardPage.test.tsx.
// The answer's numbers come from allow-listed database queries; the model only words them.
// A used-up daily AI limit is shown as a calm notice, not a red error.
import { useState } from "react";
import { isLimitReached } from "../../api/apiClient";
import { useAskProgress } from "../../hooks/useProgress";

const EXAMPLES = ["How much did I study last week?", "Which goal got most time this month?", "What's coming up?"];

export function AskProgress() {
  const ask = useAskProgress();
  const [question, setQuestion] = useState("");
  const submit = (text: string) => {
    if (!text.trim() || ask.isPending) return;
    setQuestion(text);
    ask.mutate(text.trim());
  };

  return (
    <section aria-labelledby="ask-heading" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <h2 id="ask-heading" className="font-semibold">
        Ask about your progress
      </h2>
      <div className="flex flex-wrap gap-2">
        {EXAMPLES.map((example) => (
          <button
            key={example}
            type="button"
            disabled={ask.isPending}
            onClick={() => submit(example)}
            className="min-h-11 rounded-full border border-border px-4 text-sm hover:border-accent disabled:opacity-50"
          >
            {example}
          </button>
        ))}
      </div>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          submit(question);
        }}
      >
        <label htmlFor="ask-input" className="sr-only">
          Your question
        </label>
        <input
          id="ask-input"
          value={question}
          maxLength={500}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Did I miss any sessions this week?"
          className="min-h-11 min-w-0 flex-1 rounded-xl border border-border px-3"
        />
        <button
          disabled={ask.isPending || !question.trim()}
          className="min-h-11 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-50"
        >
          Ask
        </button>
      </form>
      {ask.isPending && (
        <p role="status" className="text-sm text-muted">
          Looking at your progress…
        </p>
      )}
      {ask.data && <p className="whitespace-pre-wrap rounded-xl bg-accent-soft px-3 py-2 text-accent-ink">{ask.data.answer}</p>}
      {ask.error &&
        (isLimitReached(ask.error) ? (
          <p role="status" className="rounded-xl bg-accent-soft px-3 py-2 text-sm text-accent-ink">
            {ask.error.message}
          </p>
        ) : (
          <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
            {ask.error.message}
          </p>
        ))}
    </section>
  );
}
