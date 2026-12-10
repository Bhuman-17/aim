// NameForm.tsx — "What should AIm call you?": one field and Save. Used once on first sign-in
// (NameStep, inside ConsentGate) and on the You page to change the name later. An email is refused here
// and on the server (backend skills/display_name.py), because a "+tag" email once showed up as a name.
// Called by: components/common/ConsentGate.tsx, pages/SettingsPage.tsx.  Calls: hooks/usePilotData.ts.
// Tested in: components/common/ConsentGate.test.tsx.
import { useState, type FormEvent } from "react";
import { useUpdateProfile } from "../../hooks/usePilotData";
import { ApiError } from "../../api/apiClient";

export const looksLikeEmail = (value: string) => /@|\+\w/.test(value);

export function NameForm({ initial = "", onSaved, submitLabel = "Save" }: { initial?: string; onSaved?: () => void; submitLabel?: string }) {
  const [name, setName] = useState(initial);
  const [problem, setProblem] = useState<string | null>(null);
  const save = useUpdateProfile();
  const trimmed = name.trim();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!trimmed) return setProblem("Please enter a name.");
    if (looksLikeEmail(trimmed)) return setProblem("Please enter a name, not an email address.");
    setProblem(null);
    save.mutate(trimmed, {
      onSuccess: () => onSaved?.(),
      onError: (error) => setProblem(error instanceof ApiError && error.status === 422 ? "Please enter a name, not an email address." : "That didn't save. Please try again."),
    });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-2" noValidate>
      <label htmlFor="aim-name" className="font-medium">
        What should AIm call you?
      </label>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          id="aim-name"
          value={name}
          maxLength={60}
          autoComplete="given-name"
          onChange={(e) => {
            setName(e.target.value);
            setProblem(null);
            save.reset();
          }}
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? "aim-name-problem" : undefined}
          className="min-h-11 flex-1 rounded-xl border border-border bg-surface px-3"
        />
        <button type="submit" disabled={save.isPending} className="min-h-11 rounded-xl bg-accent px-5 font-medium text-white disabled:opacity-50">
          {submitLabel}
        </button>
      </div>
      {problem && (
        <p id="aim-name-problem" role="alert" className="text-sm text-care-ink">
          {problem}
        </p>
      )}
      {save.isSuccess && !onSaved && <p className="text-sm text-muted">Saved.</p>}
    </form>
  );
}
