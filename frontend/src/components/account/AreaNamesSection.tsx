// AreaNamesSection.tsx — "Life areas" on You: rename any of the six areas (e.g. Office → "Day job"); a blank
// name goes back to the default. The colour stays. Saved in preferences.area_names (cleaned by the backend).
// Called by: pages/SettingsPage.tsx.  Calls: hooks/usePilotData.ts, content/areas.ts.
// Tested in: components/account/AreaNamesSection.test.tsx.
import { useState, type FormEvent } from "react";
import { AREA_COLOURS, AREAS, DEFAULT_AREA_NAMES } from "../../content/areas";
import { useUpdatePreferences } from "../../hooks/usePilotData";
import type { Area, Preferences } from "../../types/api";

export function AreaNamesSection({ prefs }: { prefs: Preferences }) {
  const save = useUpdatePreferences();
  const [names, setNames] = useState<Partial<Record<Area, string>>>(prefs.area_names ?? {});
  const [saved, setSaved] = useState(false);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const clean = Object.fromEntries(
      Object.entries(names).filter(([, v]) => v && v.trim()).map(([k, v]) => [k, v!.trim()]),
    ) as Partial<Record<Area, string>>;
    save.mutate({ area_names: clean }, { onSuccess: () => setSaved(true) });
  };

  return (
    <section aria-labelledby="areas-h" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <h2 id="areas-h" className="font-semibold">Life areas</h2>
      <p className="-mt-2 text-sm text-muted">Every plan belongs to one area. Call them what you like; the colours stay.</p>
      <form onSubmit={submit} className="grid gap-2 sm:grid-cols-2">
        {AREAS.map((area) => (
          <label key={area} className="flex min-w-0 items-center gap-2 text-sm">
            <span aria-hidden className="size-3 flex-none rounded-full" style={{ background: AREA_COLOURS[area].main }} />
            <span className="w-16 flex-none truncate text-muted sm:w-20">{DEFAULT_AREA_NAMES[area]}</span>
            <input
              value={names[area] ?? ""}
              maxLength={24}
              placeholder={DEFAULT_AREA_NAMES[area]}
              aria-label={`Name for ${DEFAULT_AREA_NAMES[area]}`}
              onChange={(e) => (setSaved(false), setNames({ ...names, [area]: e.target.value }))}
              className="min-h-11 min-w-0 flex-1 rounded-xl border border-border bg-surface px-3"
            />
          </label>
        ))}
        <span className="flex items-center gap-3 sm:col-span-2">
          <button type="submit" disabled={save.isPending} className="min-h-11 rounded-xl bg-accent px-4 text-sm font-medium text-white disabled:opacity-60">
            Save names
          </button>
          {saved && <span role="status" className="text-sm text-success-ink">Saved.</span>}
          {save.isError && <span role="alert" className="text-sm text-danger-ink">That didn't save. Please try again.</span>}
        </span>
      </form>
    </section>
  );
}
