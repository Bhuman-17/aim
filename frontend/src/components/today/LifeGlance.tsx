// LifeGlance.tsx — "My life at a glance" on Today (design V2Today): one card per life area with this week's
// hours (done of planned), a bar in the area colour, and the balance warning ("Office is taking 58% of your
// time this week and Fitness is slipping") with "Preview the move" → a ReplanCard to approve, keep or undo.
// All minutes and shares come from GET /progress (backend skills/life_areas.py); nothing is computed here
// beyond formatting. Called by: pages/HomePage.tsx.  Calls: hooks/useProgress.ts, hooks/usePilotData.ts,
// content/areas.ts, components/calendar/ReplanCard.tsx.  Tested in: components/today/LifeGlance.test.tsx.
import { useState } from "react";
import { Link } from "react-router";
import { AREA_COLOURS, hoursText } from "../../content/areas";
import { usePlanChangeAction } from "../../hooks/usePilotData";
import { useBalanceFix } from "../../hooks/useProgress";
import type { AreaWeek, Balance, PlanChange } from "../../types/api";
import { useAreaName } from "../common/AreaTag";
import { ReplanCard } from "../calendar/ReplanCard";

export function LifeGlance({ areas, balance }: { areas: AreaWeek[]; balance?: Balance | null }) {
  const name = useAreaName();
  const shown = areas.filter((a) => a.planned_minutes > 0 || a.done_minutes > 0);
  return (
    <section aria-labelledby="life-h" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="life-h" className="font-display text-lg font-semibold text-ink">
          My life at a glance
        </h2>
        <Link to="/insights#balance" className="inline-flex min-h-11 items-center text-sm text-accent-ink">
          See balance in Insights →
        </Link>
      </div>
      {shown.length === 0 ? (
        <p className="rounded-2xl border border-border bg-surface p-4 text-sm text-muted">
          Nothing booked this week yet. Plans you make show here by area: office, learning, travel, fitness, family and personal.
        </p>
      ) : (
        <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          {shown.map((a, i) => {
            const c = AREA_COLOURS[a.area];
            const pct = a.planned_minutes ? Math.min(100, Math.round((a.done_minutes / a.planned_minutes) * 100)) : 0;
            const slipping = balance?.slipping_area === a.area;
            return (
              <li
                key={a.area}
                data-testid="area-card"
                className={`aim-up aim-d${Math.min(i + 1, 4)} flex flex-col gap-1.5 rounded-2xl border bg-surface p-3 ${slipping ? "border-warning-line" : "border-border"}`}
              >
                <span className="flex items-center gap-1.5 text-xs font-semibold" style={{ color: c.ink }}>
                  <span aria-hidden className="size-2 rounded-full" style={{ background: c.main }} />
                  {name(a.area)}
                </span>
                <span className="font-display text-xl font-semibold text-ink">{hoursText(a.planned_minutes)}</span>
                <span className="text-xs text-muted">
                  {hoursText(a.done_minutes)} done{slipping ? " · slipping" : ""}
                </span>
                <span className="h-1.5 overflow-hidden rounded-full bg-routine" aria-hidden>
                  <span className="aim-bar block h-full rounded-full" style={{ width: `${pct}%`, background: c.main }} />
                </span>
              </li>
            );
          })}
        </ul>
      )}
      {balance && <BalanceWarning balance={balance} />}
    </section>
  );
}

function BalanceWarning({ balance }: { balance: Balance }) {
  const name = useAreaName();
  const fix = useBalanceFix();
  const act = usePlanChangeAction();
  const [change, setChange] = useState<PlanChange | null>(null);
  const [nothing, setNothing] = useState(false);

  const preview = () =>
    fix.mutate(undefined, {
      onSuccess: (c) => (c ? setChange(c) : setNothing(true)),
    });
  const run = (action: "approve" | "reject" | "undo") =>
    change && act.mutate({ id: change.id, action }, { onSuccess: (c) => setChange(action === "reject" ? null : c) });

  const busy = name(balance.busy_area);
  const slipping = name(balance.slipping_area);
  return (
    <div role="note" aria-label="Life balance" className="flex flex-col gap-3 rounded-2xl border border-warning-line bg-warning-soft p-4">
      <p className="text-sm text-ink">
        <strong>{busy}</strong> is taking {balance.busy_share}% of your time this week and <strong>{slipping}</strong> is slipping (
        {hoursText(balance.slipping_done)} of {hoursText(balance.slipping_due)} done).
        {balance.can_fix ? " AIm can move the missed sessions into your free time." : " Nothing missed to move yet; keep an eye on it."}
      </p>
      {balance.can_fix && !change && (
        <span className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={preview}
            disabled={fix.isPending}
            className="min-h-11 rounded-xl bg-ink px-4 text-sm font-semibold text-white disabled:opacity-60"
          >
            {fix.isPending ? "Working it out…" : "Preview the move"}
          </button>
          <span className="text-xs text-muted">Nothing changes until you approve.</span>
        </span>
      )}
      {nothing && <p className="text-sm text-muted">No free time found to move them into this week.</p>}
      {fix.isError && <p role="alert" className="text-sm text-danger-ink">That didn't work. Please try again.</p>}
      {change && (
        <ReplanCard
          change={change}
          busy={act.isPending}
          onApprove={() => run("approve")}
          onReject={() => run("reject")}
          onUndo={() => run("undo")}
          onClose={() => setChange(null)}
        />
      )}
    </div>
  );
}
