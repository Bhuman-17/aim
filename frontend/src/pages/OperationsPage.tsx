// OperationsPage.tsx — Operations for AIm staff, by role (the https://api.aim-app/roles claim):
//   admin-aim    → Admin (latest eval run: models, cost, calls, tokens) and SLOs (every SLO vs target);
//   reviewer-aim → Reviewer (the eval items that failed, with the runner's reasons).
// Everyone else sees a short "not for you" note; the backend refuses them anyway (403).
// Called by: App.tsx (route "/operations"), linked from the sidebar for staff only.
// Calls: hooks/usePilotData.ts (me), api/pilotApi.ts adminApi (GET /admin/slo-report, /admin/review-queue).
// Tested in: pages/OperationsPage.test.tsx.
// Status always shows an icon AND a word (never colour alone). No user data is shown here.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "../api/apiClient";
import { adminApi } from "../api/pilotApi";
import { useMe } from "../hooks/usePilotData";
import type { SloEntry, SloReport, SloStatus } from "../types/api";

type Tab = "Admin" | "SLOs" | "Reviewer";

const STATUS: Record<SloStatus, { icon: string; tone: string }> = {
  PASS: { icon: "✓", tone: "bg-success-soft text-success-ink" },
  LIMITED: { icon: "!", tone: "bg-warning-soft text-warning-ink" },
  FAIL: { icon: "✕", tone: "bg-danger-soft text-danger-ink" },
  BLOCKED: { icon: "–", tone: "bg-routine text-ink-soft" },
};

const card = "rounded-2xl border border-border bg-surface p-4";

export function targetText(slo: SloEntry): string {
  switch (slo.kind) {
    case "rate":
      return `≥ ${slo.target}%`;
    case "max_rate":
      return `≤ ${slo.target}%`;
    case "zero":
      return "0";
    case "seconds":
      return `≤ ${slo.target} s`;
    default:
      return String(slo.target);
  }
}

function StatusBadge({ status }: { status: SloStatus }) {
  const s = STATUS[status] ?? STATUS.BLOCKED;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${s.tone}`}>
      <span aria-hidden="true">{s.icon}</span>
      {status}
    </span>
  );
}

function loadError(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) return "No evaluation run yet. Run evaluation/run_evals.py first.";
  if (error instanceof ApiError && error.status === 403) return "Your role can't see this.";
  return "Couldn't load. Please refresh.";
}

export function OperationsPage() {
  const me = useMe();
  const admin = !!me.data?.is_admin;
  const reviewer = !!me.data?.is_reviewer || admin;
  const tabs: Tab[] = [...(admin ? (["Admin", "SLOs"] as Tab[]) : []), ...(reviewer ? (["Reviewer"] as Tab[]) : [])];
  const [chosen, setChosen] = useState<Tab | null>(null);
  const tab = chosen && tabs.includes(chosen) ? chosen : tabs[0];

  if (me.isPending) return <p role="status" className="text-muted">Loading…</p>;
  if (tabs.length === 0) {
    return (
      <div className="mx-auto max-w-2xl">
        <h1 className="font-display text-2xl font-semibold">Operations</h1>
        <p className={`${card} mt-4 text-sm text-muted`}>This page is for the AIm team (admin or reviewer role).</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <h1 className="font-display text-2xl font-semibold">Operations</h1>
      <div role="tablist" aria-label="Operations" className="flex gap-1 rounded-xl border border-border bg-surface p-1 sm:w-fit">
        {tabs.map((t) => (
          <button
            key={t}
            role="tab"
            type="button"
            aria-selected={tab === t}
            onClick={() => setChosen(t)}
            className={`min-h-11 flex-1 rounded-lg px-4 text-sm font-medium ${tab === t ? "bg-accent-soft text-accent-ink" : "text-ink-soft"}`}
          >
            {t}
          </button>
        ))}
      </div>
      <div role="tabpanel" aria-label={tab}>
        {tab === "Reviewer" ? <ReviewerTab /> : <ReportTabs tab={tab} />}
      </div>
    </div>
  );
}

function ReportTabs({ tab }: { tab: Tab }) {
  const report = useQuery({ queryKey: ["admin", "slo-report"], queryFn: adminApi.sloReport, retry: false });
  if (report.isPending) return <p role="status" className="text-muted">Loading the latest run…</p>;
  if (report.error) return <p className={`${card} text-sm text-care-ink`}>{loadError(report.error)}</p>;
  return tab === "Admin" ? <AdminTab report={report.data} /> : <SloTab report={report.data} />;
}

function AdminTab({ report }: { report: SloReport }) {
  const finished = new Date(report.finished);
  const tokens = Object.entries(report.cost.tokens ?? {});
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile label="Last run" value={report.run} hint={`${finished.toLocaleString()} · ${report.commit}`} />
        <Tile label="Spent" value={`$${report.cost.spent_usd.toFixed(2)}`} hint={`cap $${report.cost.cap_usd.toFixed(2)}`} />
        <Tile label="Model calls" value={String(report.cost.calls)} hint={Object.values(report.models).join(" · ")} />
        <Tile
          label="SLOs passing"
          value={`${report.counts.PASS ?? 0} of ${Object.keys(report.slo).length}`}
          hint={`${report.counts.FAIL ?? 0} failing · ${report.counts.BLOCKED ?? 0} blocked`}
        />
      </div>
      <section aria-labelledby="tokens-title" className={card}>
        <h2 id="tokens-title" className="font-semibold">
          Tokens by model
        </h2>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-muted">
                <th className="py-1 pr-3 font-medium">Model</th>
                <th className="py-1 pr-3 text-right font-medium">Calls</th>
                <th className="py-1 pr-3 text-right font-medium">Input</th>
                <th className="py-1 pr-3 text-right font-medium">Cached</th>
                <th className="py-1 text-right font-medium">Output</th>
              </tr>
            </thead>
            <tbody>
              {tokens.map(([model, t]) => (
                <tr key={model} className="border-t border-border tabular-nums">
                  <td className="py-1.5 pr-3">{model}</td>
                  <td className="py-1.5 pr-3 text-right">{t.calls.toLocaleString()}</td>
                  <td className="py-1.5 pr-3 text-right">{t.input.toLocaleString()}</td>
                  <td className="py-1.5 pr-3 text-right">{t.cached.toLocaleString()}</td>
                  <td className="py-1.5 text-right">{t.output.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <p className="text-xs text-muted">
        Numbers come from the evaluation runner (evaluation/run_evals.py), not from live users. Live usage across users is not
        shown: row-level security keeps each person's data private.
      </p>
    </div>
  );
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="min-w-0 rounded-2xl border border-border bg-surface p-4">
      <p className="text-xs font-semibold text-muted">{label}</p>
      <p className="mt-1 truncate font-display text-xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="truncate text-xs text-muted">{hint}</p>}
    </div>
  );
}

function SloTab({ report }: { report: SloReport }) {
  const groups = new Map<string, [string, SloEntry][]>();
  for (const entry of Object.entries(report.slo)) {
    const list = groups.get(entry[1].group) ?? [];
    list.push(entry);
    groups.set(entry[1].group, list);
  }
  return (
    <div className="flex flex-col gap-4">
      {[...groups.entries()].map(([group, entries]) => (
        <section key={group} aria-label={group} className={card}>
          <h2 className="font-semibold">{group}</h2>
          <ul className="mt-2 flex flex-col divide-y divide-border">
            {entries.map(([key, slo]) => (
              <li key={key} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
                <span className="min-w-0 flex-1">{slo.label}</span>
                <span className="tabular-nums text-muted">target {targetText(slo)}</span>
                <span className="w-20 text-right font-semibold tabular-nums">{slo.display ?? "–"}</span>
                <StatusBadge status={slo.status} />
                {slo.failing.length > 0 && (
                  <span className="w-full text-xs text-muted">Failing: {slo.failing.slice(0, 12).join(", ")}</span>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function ReviewerTab() {
  const queue = useQuery({ queryKey: ["admin", "review-queue"], queryFn: adminApi.reviewQueue, retry: false });
  if (queue.isPending) return <p role="status" className="text-muted">Loading the review queue…</p>;
  if (queue.error) return <p className={`${card} text-sm text-care-ink`}>{loadError(queue.error)}</p>;
  const { items, run } = queue.data;
  return (
    <section aria-labelledby="queue-title" className={card}>
      <h2 id="queue-title" className="font-semibold">
        To review {run ? <span className="font-normal text-muted">· run {run}</span> : null}
      </h2>
      {items.length === 0 ? (
        <p className="mt-2 text-sm text-muted">Nothing failed in the last run.</p>
      ) : (
        <ul className="mt-2 flex flex-col divide-y divide-border">
          {items.map((item) => (
            <li key={item.id} className="py-2">
              <p className="text-sm font-semibold">{item.id}</p>
              {item.error && <p className="text-xs text-care-ink">Error: {item.error}</p>}
              <ul className="mt-1 flex flex-col gap-1">
                {item.checks.map((c) => (
                  <li key={c.check} className="text-xs">
                    <span className="font-medium">{c.check}</span> <span className="break-words text-muted">{c.reason}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
