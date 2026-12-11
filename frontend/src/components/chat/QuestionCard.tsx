// QuestionCard.tsx — The Clarifier's questions as tap chips (plus a date picker or "Other" text).
// Called by: pages/ChatPage.tsx.  Tested in: pages/ChatPage.test.tsx, components/chat/QuestionCard.test.tsx.
// With `initial` it is the "Change my answers" card: the earlier picks are selected, the button updates the plan.
// Dates and numbers come from the user's own taps here, never from the model (CLAUDE.md rule 1).
// multi_select questions let several chips be on at once (plus "Other"); the answer is sent as one
// comma-separated string.
import { useState } from "react";
import type { Question } from "../../types/api";

interface Props {
  questions: Question[];
  disabled?: boolean;
  onSubmit: (answers: Record<string, string>) => void;
  /** "Change my answers": the earlier picks, shown selected; the button then updates the plan. */
  initial?: Record<string, string>;
  onCancel?: () => void;
}

/** The earlier answers -> the card's state (taps on options, the rest as "Other" text). */
export function startState(questions: Question[], initial: Record<string, string> = {}) {
  const answers: Record<string, string> = {};
  const otherOpen: Record<string, boolean> = {};
  const picked: Record<string, string[]> = {};
  for (const q of questions) {
    const value = initial[q.id];
    if (!value) continue;
    const isOption = (v: string) => q.options.some((o) => o.value === v);
    if (q.multi_select) {
      const parts = value.split(",").map((v) => v.trim()).filter(Boolean);
      picked[q.id] = parts.filter(isOption);
      const other = parts.filter((v) => !isOption(v)).join(", ");
      if (other) {
        otherOpen[q.id] = true;
        answers[q.id] = other;
      }
    } else {
      answers[q.id] = value;
      if (!isOption(value)) otherOpen[q.id] = true;
    }
  }
  return { answers, otherOpen, picked };
}

const chip = (selected: boolean) =>
  `min-h-11 rounded-full border px-4 text-sm transition ${
    selected ? "border-accent bg-accent text-white" : "border-border bg-surface text-ink hover:border-accent"
  }`;

export function QuestionCard({ questions, disabled, onSubmit, initial, onCancel }: Props) {
  const [start] = useState(() => startState(questions, initial));
  const [answers, setAnswers] = useState<Record<string, string>>(start.answers);
  const [otherOpen, setOtherOpen] = useState<Record<string, boolean>>(start.otherOpen);
  const [picked, setPicked] = useState<Record<string, string[]>>(start.picked);
  const set = (id: string, value: string) => setAnswers((a) => ({ ...a, [id]: value }));
  const toggle = (id: string, value: string) =>
    setPicked((p) => {
      const now = p[id] ?? [];
      return { ...p, [id]: now.includes(value) ? now.filter((v) => v !== value) : [...now, value] };
    });
  const answerOf = (q: Question): string => {
    if (!q.multi_select) return answers[q.id] ?? "";
    const parts = [...(picked[q.id] ?? [])];
    if (otherOpen[q.id] && answers[q.id]?.trim()) parts.push(answers[q.id].trim());
    return parts.join(", ");
  };
  const missing = questions.filter((q) => !answerOf(q).trim()).length;

  return (
    <form
      className="flex flex-col gap-5 rounded-2xl border border-border bg-surface p-4 sm:p-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (missing === 0) onSubmit(Object.fromEntries(questions.map((q) => [q.id, answerOf(q)])));
      }}
    >
      <p className="text-sm text-muted">
        {initial ? "Change any answer, and AIm will update the plan." : "A few quick questions so the plan fits you."}
      </p>
      {questions.map((q) => {
        const isOption = q.options.some((o) => o.value === answers[q.id]);
        return (
          <fieldset key={q.id} className="flex flex-col gap-2">
            <legend className="mb-2 font-medium">
              {q.text}
              {q.multi_select && <span className="ml-2 text-xs font-normal text-muted">Pick all that apply</span>}
            </legend>
            <div className="flex flex-wrap gap-2">
              {q.multi_select && q.options.map((o) => {
                const on = (picked[q.id] ?? []).includes(o.value);
                return (
                  <button type="button" key={o.value} aria-pressed={on} className={chip(on)} onClick={() => toggle(q.id, o.value)}>
                    {o.label}
                  </button>
                );
              })}
              {!q.multi_select && q.options.map((o) => (
                <button
                  type="button"
                  key={o.value}
                  aria-pressed={answers[q.id] === o.value}
                  className={chip(answers[q.id] === o.value)}
                  onClick={() => {
                    set(q.id, o.value);
                    setOtherOpen((s) => ({ ...s, [q.id]: false }));
                  }}
                >
                  {o.label}
                </button>
              ))}
              {q.allow_free_text && (
                <button
                  type="button"
                  aria-pressed={!!otherOpen[q.id]}
                  className={chip(!!otherOpen[q.id])}
                  onClick={() => {
                    if (q.multi_select) {
                      setOtherOpen((s) => ({ ...s, [q.id]: !s[q.id] }));
                      return;
                    }
                    setOtherOpen((s) => ({ ...s, [q.id]: true }));
                    if (isOption) set(q.id, "");
                  }}
                >
                  {q.kind === "date" ? "Pick a date" : "Other"}
                </button>
              )}
            </div>
            {otherOpen[q.id] &&
              (q.kind === "date" ? (
                <input
                  type="date"
                  aria-label={q.text}
                  className="min-h-11 rounded-xl border border-border px-3"
                  value={answers[q.id] ?? ""}
                  onChange={(e) => set(q.id, e.target.value)}
                />
              ) : (
                <input
                  aria-label={q.text}
                  maxLength={300}
                  placeholder="Type your answer"
                  className="min-h-11 rounded-xl border border-border px-3"
                  value={answers[q.id] ?? ""}
                  onChange={(e) => set(q.id, e.target.value)}
                />
              ))}
          </fieldset>
        );
      })}
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          disabled={disabled || missing > 0}
          className="min-h-11 flex-1 rounded-xl bg-accent px-5 font-medium text-white disabled:opacity-50"
        >
          {missing > 0 ? `Answer ${missing} more` : initial ? "Update my plan" : "Build my plan"}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel} className="min-h-11 rounded-xl border border-border px-5 text-sm">
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}
