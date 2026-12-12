// SettingsPage.tsx — The "You" page: the name AIm calls you (components/account/NameForm.tsx), working hours, workdays, focus level, sessions per day (stored in
// `preferences`), how much AIm does on its own (Assistant / Co-pilot / Autopilot), reminders and quiet hours
// (components/notifications/ReminderSettings.tsx), "What AIm remembers" (facts, each editable / deletable), plus "Your notes" (uploaded PDFs, with Delete). The scheduler, the re-planner and the Clarifier all read these, so users are not asked twice.
// At the bottom: Sign out, "Export my data" (components/account/ExportDataSection.tsx) (Auth0 mode) and "Delete my account" (components/account/DeleteAccountSection.tsx).
// Called by: App.tsx (route /settings).  Calls: hooks/usePilotData.ts, auth/session.ts.
// Tested in: components/account/DeleteAccountSection.test.tsx, by hand at 390 / 1280 px.
import { PageHeader } from "../components/common/PageHeader";
import { YOU } from "../content/pages";
import { useEffect, useState, type ReactNode } from "react";
import { AreaNamesSection } from "../components/account/AreaNamesSection";
import { DeleteAccountSection } from "../components/account/DeleteAccountSection";
import { ExportDataSection } from "../components/account/ExportDataSection";
import { NameForm } from "../components/account/NameForm";
import { MemorySection } from "../components/memory/MemorySection";
import { NotesList } from "../components/notes/NotesList";
import { ReminderSettings } from "../components/notifications/ReminderSettings";
import { canSignOut, signOut } from "../auth/session";
import { useMe, useUpdatePreferences } from "../hooks/usePilotData";
import { AUTONOMY } from "../content/autonomy";
import type { Preferences } from "../types/api";
import { LegalLinks } from "./LegalPage";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const field = "min-h-11 rounded-xl border border-border bg-surface px-3";

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
      <span>
        <span className="font-medium">{label}</span>
        {hint && <span className="block text-xs text-muted">{hint}</span>}
      </span>
      {children}
    </label>
  );
}

export function SettingsPage() {
  const me = useMe();
  const save = useUpdatePreferences();
  const [draft, setDraft] = useState<Preferences | null>(null);

  useEffect(() => {
    if (me.data) setDraft(me.data.preferences);
  }, [me.data]);

  if (!draft) return <p className="text-muted">Loading…</p>;

  const set = (changes: Partial<Preferences>) => {
    setDraft({ ...draft, ...changes });
    save.reset();
  };
  const toggleDay = (day: number) =>
    set({
      work_weekdays: draft.work_weekdays.includes(day)
        ? draft.work_weekdays.filter((d) => d !== day)
        : [...draft.work_weekdays, day].sort(),
    });

  return (
    <div className="flex flex-col gap-4">
      <header>
        <PageHeader title={YOU.title} hint={YOU.hint} />
        {me.data?.email && <p className="text-sm text-muted">Signed in with {me.data.email}</p>}
      </header>

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-2">
      <div className="flex min-w-0 flex-col gap-4">
      <section aria-label="Your name" className="rounded-2xl border border-border bg-surface p-4">
        <NameForm key={me.data?.display_name ?? ""} initial={me.data?.display_name ?? ""} submitLabel="Save name" />
      </section>

      <AreaNamesSection prefs={draft} />

      <section className="flex flex-col gap-4 rounded-2xl border border-border bg-surface p-4">
        <Row label="Day starts">
          <input type="time" value={draft.day_start.slice(0, 5)} onChange={(e) => set({ day_start: e.target.value })} className={field} />
        </Row>
        <Row label="Day ends">
          <input type="time" value={draft.day_end.slice(0, 5)} onChange={(e) => set({ day_end: e.target.value })} className={field} />
        </Row>

        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 font-medium">Days AIm may plan work</legend>
          <div className="flex flex-wrap gap-2">
            {DAYS.map((label, day) => {
              const on = draft.work_weekdays.includes(day);
              return (
                <button
                  key={label}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggleDay(day)}
                  className={`min-h-11 min-w-11 rounded-full border px-3 text-sm font-medium ${
                    on ? "border-accent bg-accent text-white" : "border-border bg-surface text-ink"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </fieldset>

        <Row label="Focus level" hint="How long one session is">
          <select value={draft.focus_level} onChange={(e) => set({ focus_level: e.target.value as Preferences["focus_level"] })} className={field}>
            <option value="low">Low (30 min)</option>
            <option value="medium">Medium (60 min)</option>
            <option value="high">High (90 min)</option>
          </select>
        </Row>

        <Row label="Sessions per day" hint="For one goal, at most">
          <select value={draft.max_sessions_per_day} onChange={(e) => set({ max_sessions_per_day: Number(e.target.value) })} className={field}>
            {[1, 2, 3, 4, 5, 6].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </Row>

        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 font-medium">How much AIm does on its own</legend>
          {AUTONOMY.map((option) => (
            <label
              key={option.value}
              className={`flex min-h-11 cursor-pointer gap-3 rounded-xl border p-3 ${
                draft.autonomy === option.value ? "border-accent bg-accent-soft" : "border-border"
              }`}
            >
              <input
                type="radio"
                name="autonomy"
                value={option.value}
                checked={draft.autonomy === option.value}
                onChange={() => set({ autonomy: option.value })}
                className="mt-1"
              />
              <span>
                <span className="font-medium">{option.label}</span>
                <span className="block text-sm text-muted">{option.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>
      </section>

      <ReminderSettings draft={draft} set={set} />

      <button
        onClick={() => save.mutate(draft)}
        disabled={save.isPending}
        className="min-h-11 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-60"
      >
        {save.isSuccess ? "Saved" : "Save"}
      </button>
      {save.error && <p className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">{save.error.message}</p>}

      </div>
      <div className="flex min-w-0 flex-col gap-4">
      <MemorySection />

      <NotesList />

      {canSignOut && (
        <button onClick={signOut} className="min-h-11 rounded-xl border border-border px-4 font-medium">
          Sign out
        </button>
      )}
      <ExportDataSection />
      <DeleteAccountSection />
      <section aria-label="About AIm" className="rounded-2xl border border-border bg-surface p-4">
        <h2 className="font-semibold">About AIm</h2>
        <LegalLinks className="text-sm" />
      </section>
      </div>
      </div>
    </div>
  );
}
