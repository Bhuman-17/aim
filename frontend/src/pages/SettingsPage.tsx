// SettingsPage.tsx — Working hours, workdays, focus level and approval mode (stored in `preferences`).
// The scheduler and the Clarifier both read these, so users are not asked the same thing twice.
import { useEffect, useState } from "react";
import { useMe, useUpdatePreferences } from "../hooks/usePilotData";
import type { Preferences } from "../types/api";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function SettingsPage() {
  const me = useMe();
  const save = useUpdatePreferences();
  const [draft, setDraft] = useState<Preferences | null>(null);

  useEffect(() => {
    if (me.data) setDraft(me.data.preferences);
  }, [me.data]);

  if (!draft) return <p className="text-slate-500">Loading…</p>;

  const toggleDay = (day: number) =>
    setDraft({
      ...draft,
      work_weekdays: draft.work_weekdays.includes(day)
        ? draft.work_weekdays.filter((d) => d !== day)
        : [...draft.work_weekdays, day].sort(),
    });

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-4">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <p className="text-sm text-slate-500">Signed in as {me.data?.display_name ?? me.data?.email}</p>

      <label className="flex items-center justify-between">
        Day starts
        <input type="time" value={draft.day_start.slice(0, 5)} onChange={(e) => setDraft({ ...draft, day_start: e.target.value })} className="rounded border p-2" />
      </label>
      <label className="flex items-center justify-between">
        Day ends
        <input type="time" value={draft.day_end.slice(0, 5)} onChange={(e) => setDraft({ ...draft, day_end: e.target.value })} className="rounded border p-2" />
      </label>

      <div className="flex flex-wrap gap-2">
        {DAYS.map((label, day) => (
          <button
            key={label}
            onClick={() => toggleDay(day)}
            className={`rounded-full px-3 py-1 text-sm ${draft.work_weekdays.includes(day) ? "bg-slate-900 text-white" : "bg-white"}`}
          >
            {label}
          </button>
        ))}
      </div>

      <label className="flex items-center justify-between">
        Focus level (session length)
        <select value={draft.focus_level} onChange={(e) => setDraft({ ...draft, focus_level: e.target.value as Preferences["focus_level"] })} className="rounded border p-2">
          <option value="low">Low (30 min)</option>
          <option value="medium">Medium (60 min)</option>
          <option value="high">High (90 min)</option>
        </select>
      </label>

      <label className="flex items-center justify-between">
        When plans change
        <select value={draft.approval_mode} onChange={(e) => setDraft({ ...draft, approval_mode: e.target.value as Preferences["approval_mode"] })} className="rounded border p-2">
          <option value="ask">Ask me first</option>
          <option value="auto">Move sessions and tell me</option>
        </select>
      </label>

      <button onClick={() => save.mutate(draft)} className="rounded-lg bg-slate-900 px-4 py-2 text-white" disabled={save.isPending}>
        {save.isSuccess ? "Saved" : "Save"}
      </button>
      {save.error && <p className="text-sm text-red-600">{save.error.message}</p>}
    </div>
  );
}
