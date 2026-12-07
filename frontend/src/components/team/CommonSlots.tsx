// CommonSlots.tsx — "When is everyone free?": times in the next 7 days when every member is free.
// Called by: pages/TeamPage.tsx.  Calls: hooks/useTeams.ts (GET /teams/{id}/free-slots).
// Tested in: pages/TeamPage.test.tsx.
// Busy/free only: the server combines everyone's busy times without titles (app_team_busy).
import { useMemo, useState } from "react";
import { useCommonSlots } from "../../hooks/useTeams";
import { minutesText } from "../progress/format";

const LENGTHS = [30, 60, 120];

export function CommonSlots({ teamId }: { teamId: string }) {
  const [minutes, setMinutes] = useState(60);
  const [start, end] = useMemo(() => {
    const now = new Date();
    now.setSeconds(0, 0);
    return [now, new Date(now.getTime() + 7 * 24 * 3600 * 1000)];
  }, []);
  const slots = useCommonSlots(teamId, start, end, minutes);
  const byDay = new Map<string, typeof slots.data>();
  for (const s of slots.data ?? []) {
    const day = new Date(s.starts_at).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
    byDay.set(day, [...(byDay.get(day) ?? []), s]);
  }
  const time = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });

  return (
    <section aria-labelledby="slots-heading" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <div>
        <h2 id="slots-heading" className="font-semibold">
          When is everyone free?
        </h2>
        <p className="text-sm text-muted">Next 7 days, in your working hours. Nobody's plans are shown, only free time.</p>
      </div>
      <div role="radiogroup" aria-label="At least" className="flex gap-2">
        {LENGTHS.map((m) => (
          <button
            key={m}
            role="radio"
            aria-checked={minutes === m}
            onClick={() => setMinutes(m)}
            className={`min-h-11 rounded-full border px-4 text-sm ${minutes === m ? "border-accent bg-accent text-white" : "border-border"}`}
          >
            {minutesText(m)}
          </button>
        ))}
      </div>
      {slots.isLoading && <p className="text-sm text-muted">Finding free time…</p>}
      {slots.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {slots.error.message}
        </p>
      )}
      {slots.isSuccess && byDay.size === 0 && (
        <p className="text-sm text-muted">No time when everyone is free for {minutesText(minutes)}. Try a shorter length.</p>
      )}
      <ul className="flex flex-col gap-2">
        {[...byDay.entries()].slice(0, 7).map(([day, list]) => (
          <li key={day} className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-3">
            <span className="w-28 shrink-0 text-sm font-medium">{day}</span>
            <span className="flex flex-wrap gap-2">
              {(list ?? []).slice(0, 4).map((s) => (
                <span key={s.starts_at} className="rounded-full bg-success-soft px-3 py-1 text-sm text-success-ink">
                  {time(s.starts_at)}–{time(s.ends_at)}
                </span>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
