// ReminderSettings.tsx — The "Reminders" card on the You page: "N min before", "deadline in N days",
// "goal at risk", quiet hours, and the opt-in daily briefing email. Part of the page's one Save.
// Called by: pages/SettingsPage.tsx.  Calls: nothing (edits the page's draft).
// Tested in: components/notifications/ReminderSettings.test.tsx, by hand at 375 / 1280 px.
// The reminder job (backend jobs/reminders.py) reads these every few minutes.
import type { ReactNode } from "react";
import type { Preferences } from "../../types/api";

const field = "min-h-11 rounded-xl border border-border bg-surface px-3";
const hhmm = (t: string | null) => (t ?? "").slice(0, 5);

function Check({ checked, onChange, label, hint }: { checked: boolean; onChange: (on: boolean) => void; label: string; hint?: string }) {
  return (
    <label className="flex min-h-11 cursor-pointer items-start gap-3">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="mt-1 h-5 w-5 shrink-0" />
      <span>
        <span className="font-medium">{label}</span>
        {hint && <span className="block text-xs text-muted">{hint}</span>}
      </span>
    </label>
  );
}

function Inline({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="ml-8 flex flex-wrap items-center gap-2 text-sm">
      <span>{label}</span>
      {children}
    </label>
  );
}

export function ReminderSettings({ draft, set }: { draft: Preferences; set: (changes: Partial<Preferences>) => void }) {
  const quiet = draft.quiet_start !== null && draft.quiet_end !== null;
  return (
    <section aria-labelledby="reminders-title" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <h2 id="reminders-title" className="font-semibold">
        Reminders
      </h2>
      <p className="-mt-2 text-sm text-muted">They appear under the bell. Nothing is sent to your phone unless you add the .ics file.</p>

      <Check checked={draft.reminders_on} onChange={(on) => set({ reminders_on: on })} label="Before each session and before deadlines" />
      {draft.reminders_on && (
        <>
          <Inline label="Remind me">
            <select aria-label="Minutes before a session" value={draft.reminder_minutes} onChange={(e) => set({ reminder_minutes: Number(e.target.value) })} className={field}>
              {[5, 10, 15, 30, 60].map((m) => (
                <option key={m} value={m}>
                  {m} min before
                </option>
              ))}
            </select>
          </Inline>
          <Inline label="Deadline warning">
            <select aria-label="Days before a deadline" value={draft.deadline_days} onChange={(e) => set({ deadline_days: Number(e.target.value) })} className={field}>
              {[1, 2, 3, 5, 7, 14].map((d) => (
                <option key={d} value={d}>
                  {d} {d === 1 ? "day" : "days"} before
                </option>
              ))}
            </select>
          </Inline>
        </>
      )}

      <Check
        checked={draft.at_risk_alerts}
        onChange={(on) => set({ at_risk_alerts: on })}
        label="Tell me when a goal is at risk"
        hint="At most once a week per goal, with what would help."
      />

      <Check
        checked={quiet}
        onChange={(on) => set(on ? { quiet_start: "22:00", quiet_end: "07:00" } : { quiet_start: null, quiet_end: null })}
        label="Quiet hours"
        hint="No reminders or emails in this window."
      />
      {quiet && (
        <div className="ml-8 flex flex-wrap items-center gap-2 text-sm">
          <label className="flex items-center gap-2">
            From
            <input type="time" aria-label="Quiet hours start" value={hhmm(draft.quiet_start)} onChange={(e) => set({ quiet_start: e.target.value })} className={field} />
          </label>
          <label className="flex items-center gap-2">
            to
            <input type="time" aria-label="Quiet hours end" value={hhmm(draft.quiet_end)} onChange={(e) => set({ quiet_end: e.target.value })} className={field} />
          </label>
        </div>
      )}

      <Check
        checked={draft.briefing_email}
        onChange={(on) => set({ briefing_email: on })}
        label="Daily briefing email"
        hint="Today's sessions and how your goals stand, to your sign-in email. Off unless you turn it on."
      />
      {draft.briefing_email && (
        <Inline label="Send it at">
          <select aria-label="Briefing hour" value={draft.briefing_hour} onChange={(e) => set({ briefing_hour: Number(e.target.value) })} className={field}>
            {Array.from({ length: 24 }, (_, h) => (
              <option key={h} value={h}>
                {String(h).padStart(2, "0")}:00
              </option>
            ))}
          </select>
        </Inline>
      )}
      <Check
        checked={!!draft.weekly_email}
        onChange={(on) => set({ weekly_email: on })}
        label="Weekly check-in email"
        hint="On Sunday evening: last week's sessions, hours per life area and what slipped. Off unless you turn it on."
      />
    </section>
  );
}
