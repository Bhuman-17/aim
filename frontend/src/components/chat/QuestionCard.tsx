// QuestionCard.tsx — The Clarifier's questions as tap chips (plus a date picker or "Other" text).
// Called by: pages/ChatPage.tsx.  Tested in: pages/ChatPage.test.tsx, components/chat/QuestionCard.test.tsx.
// With `initial` it is the "Change my answers" card: the earlier picks are selected, the button updates the plan.
// Dates and numbers come from the user's own taps here, never from the model (CLAUDE.md rule 1).
// multi_select questions let several chips be on at once (plus "Other"); the answer is sent as one
// comma-separated string.
// Round 1 may carry "I assumed these. Tap to change" chips (saved memory, playbook defaults): an edited
// chip is sent as "assumed_<key>". The optional extras (`optional`) first show an offer: "Answer N more"
// opens them (any subset may be answered), "Skip, it's fine" sends no answers and AIm plans.
import { useState } from "react";
import type { AssumedChip, Question } from "../../types/api";

interface Props {
  questions: Question[];
  disabled?: boolean;
  onSubmit: (answers: Record<string, string>) => void;
  /** "Change my answers": the earlier picks, shown selected; the button then updates the plan. */
  initial?: Record<string, string>;
  onCancel?: () => void;
  /** "I assumed these. Tap to change" (round 1 only). */
  assumed?: AssumedChip[];
  /** The optional extras: an offer first, all answers optional. */
  optional?: boolean;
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

export function QuestionCard({ questions, disabled, onSubmit, initial, onCancel, assumed = [], optional = false }: Props) {
  const [opened, setOpened] = useState(!optional);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState<string | null>(null);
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
  const missing = optional ? 0 : questions.filter((q) => !answerOf(q).trim()).length;
  const changed = Object.fromEntries(
    Object.entries(edits)
      .filter(([key, v]) => v.trim() && v.trim() !== assumed.find((c) => c.key === key)?.value)
      .map(([key, v]) => [`assumed_${key}`, v.trim()]),
  );

  if (!opened) {
    const topics = questions.map((q) => q.text.replace(/\?$/, "").toLowerCase()).join(", ");
    return (
      <section aria-label="More questions (optional)" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4 sm:p-5">
        <p className="text-sm text-ink">
          Want it more tailored? {questions.length} quick extra{questions.length === 1 ? "" : "s"}: {topics}.
        </p>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={disabled} onClick={() => setOpened(true)} className="min-h-11 rounded-xl bg-accent px-5 text-sm font-semibold text-white disabled:opacity-50">
            Answer {questions.length} more
          </button>
          <button type="button" disabled={disabled} onClick={() => onSubmit({})} className="min-h-11 rounded-xl border border-border px-5 text-sm font-semibold">
            Skip, it's fine
          </button>
        </div>
      </section>
    );
  }

  return (
    <form
      className="flex flex-col gap-5 rounded-2xl border border-border bg-surface p-4 sm:p-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (missing > 0) return;
        const given = questions.map((q) => [q.id, answerOf(q)] as const).filter(([, v]) => !optional || v.trim());
        onSubmit({ ...Object.fromEntries(given), ...changed });
      }}
    >
      <p className="text-sm text-muted">
        {initial
          ? "Change any answer, and AIm will update the plan."
          : optional
            ? "Answer any of these; skip the rest."
            : "A few quick questions so the plan fits you."}
      </p>
      {assumed.length > 0 && !initial && (
        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium">I assumed these. Tap to change:</p>
          <div className="flex flex-wrap gap-2">
            {assumed.map((c) =>
              editing === c.key ? (
                <input
                  key={c.key}
                  autoFocus
                  aria-label={c.label}
                  maxLength={120}
                  value={edits[c.key] ?? c.value}
                  onChange={(e) => setEdits((x) => ({ ...x, [c.key]: e.target.value }))}
                  onBlur={() => setEditing(null)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === "Escape") {
                      e.preventDefault();
                      setEditing(null);
                    }
                  }}
                  className="min-h-11 rounded-full border border-accent px-4 text-sm"
                />
              ) : (
                <button
                  key={c.key}
                  type="button"
                  onClick={() => setEditing(c.key)}
                  aria-label={`${c.label}: ${edits[c.key]?.trim() || c.value}. Change`}
                  className="min-h-11 rounded-full border border-dashed border-border-strong bg-routine px-4 text-sm text-ink"
                >
                  {c.label}: {edits[c.key]?.trim() || c.value} <span aria-hidden>✎</span>
                </button>
              ),
            )}
          </div>
        </div>
      )}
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
          {missing > 0 ? `Answer ${missing} more` : initial ? "Update my plan" : optional ? "Use these answers" : "Build my plan"}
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
