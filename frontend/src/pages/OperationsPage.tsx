// OperationsPage.tsx — Operations for AIm staff, by role (the https://api.aim-app/roles claim):
//   admin-aim    → Admin (latest eval run: models, cost, calls, tokens) and SLOs (every SLO vs target);
//   reviewer-aim → Reviewer: one queue of users' 👎 (what they chose to share), Safety Gate refusals
//                  (category only) and failed eval items, each with Resolve / Escalate (escalated: admins resolve).
// Everyone else sees a short "not for you" note; the backend refuses them anyway (403).
// Called by: App.tsx (route "/operations"), linked from the sidebar for staff only.
// Calls: hooks/usePilotData.ts (me), api/pilotApi.ts adminApi (GET /admin/slo-report, /admin/review-queue,
//        POST /admin/review-items/{id}/resolve|escalate).
// Tested in: pages/OperationsPage.test.tsx.
// Status always shows an icon AND a word (never colour alone). User text appears only when the user
// shared it with a 👎.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "../api/apiClient";
import { EmptyState } from "../components/common/EmptyState";
import { PageHeader } from "../components/common/PageHeader";
import { OPERATIONS } from "../content/pages";
import { adminApi } from "../api/pilotApi";
import { useMe } from "../hooks/usePilotData";
import type { ReviewItem, ReviewStatus, SloEntry, SloReport, SloStatus } from "../types/api";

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
  if (error instanceof ApiError && error.status === 403) return "Your role can't see this part of Operations.";
  return "Operations couldn't reach the server just now. Please try again in a moment.";
}

function LoadProblem({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <div role="alert" className={`${card} flex flex-col items-start gap-3 sm:flex-row sm:items-center`}>
      <p className="flex-1 text-sm text-care-ink">{loadError(error)}</p>
      <button type="button" onClick={onRetry} className="min-h-11 rounded-xl border border-border px-4 text-sm font-medium">
        Try again
      </button>
    </div>
  );
}

function NoRunYet() {
  return (
    <EmptyState title="No evaluation run yet">
      The SLO table and costs appear here after the first full evaluation run (evaluation/run_evals.py). Live users are never
      measured here.
    </EmptyState>
  );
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
        <PageHeader title={OPERATIONS.title} hint={OPERATIONS.hint} />
        <p className={`${card} mt-4 text-sm text-muted`}>This page is for the AIm team (admin or reviewer role).</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title={OPERATIONS.title} hint={OPERATIONS.hint} />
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
  if (report.error) return <LoadProblem error={report.error} onRetry={() => void report.refetch()} />;
  if (!report.data) return <NoRunYet />;
  return tab === "Admin" ? <AdminTab report={report.data} /> : <SloTab report={report.data} />;
}

function AdminTab({ report }: { report: SloReport }) {
  const finished = report.finished ? new Date(report.finished).toLocaleString() : "time unknown";
  const tokens = Object.entries(report.cost.tokens ?? {});
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile label="Last run" value={report.run} hint={report.commit ? `${finished} · ${report.commit}` : finished} />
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
          {tokens.length === 0 ? (
            <p className="text-sm text-muted">This run didn't record tokens.</p>
          ) : (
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
          )}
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
  if (groups.size === 0) {
    return (
      <EmptyState title="No SLOs in this run">The last run measured nothing against a target. Run the full evaluation to fill this in.</EmptyState>
    );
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
                {(slo.failing ?? []).length > 0 && (
                  <span className="w-full text-xs text-muted">Failing: {(slo.failing ?? []).slice(0, 12).join(", ")}</span>
                )}
                {slo.status === "BLOCKED" && slo.note && <span className="w-full text-xs text-muted">Not measured: {slo.note}</span>}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

const SOURCE: Record<ReviewItem["source"], string> = {
  feedback: "👎 from a user",
  safety: "Safety refusal",
  eval: "Eval item",
};

const REVIEW_STATUS: Record<ReviewStatus, { icon: string; word: string; tone: string }> = {
  open: { icon: "○", word: "Open", tone: "bg-routine text-ink-soft" },
  escalated: { icon: "↑", word: "Escalated", tone: "bg-warning-soft text-warning-ink" },
  resolved: { icon: "✓", word: "Resolved", tone: "bg-success-soft text-success-ink" },
};

function ReviewerTab() {
  const [view, setView] = useState<"todo" | "resolved">("todo");
  const queue = useQuery({ queryKey: ["admin", "review-queue"], queryFn: () => adminApi.reviewQueue(), retry: false });
  if (queue.isPending) return <p role="status" className="text-muted">Loading the review queue…</p>;
  if (queue.error) return <LoadProblem error={queue.error} onRetry={() => void queue.refetch()} />;
  const { items, run, counts } = queue.data;
  const shown = items.filter((i) => (view === "resolved" ? i.status === "resolved" : i.status !== "resolved"));
  return (
    <section aria-labelledby="queue-title" className={`${card} flex flex-col gap-3`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="queue-title" className="font-semibold">
          Review queue {run ? <span className="font-normal text-muted">· eval run {run}</span> : null}
        </h2>
        <div role="group" aria-label="Show" className="flex gap-1">
          {(["todo", "resolved"] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => setView(v)}
              className={`min-h-11 rounded-xl border px-3 text-sm ${view === v ? "border-accent bg-accent-soft text-accent-ink" : "border-border"}`}
            >
              {v === "todo" ? `To do (${counts.open + counts.escalated})` : `Resolved (${counts.resolved})`}
            </button>
          ))}
        </div>
      </div>
      {shown.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-4 text-sm text-muted">
          {view === "todo"
            ? "Nothing to review. 👎 feedback, safety refusals (category only) and failed eval items land here."
            : "Nothing resolved yet."}
        </p>
      ) : (
        <ul className="flex flex-col divide-y divide-border">
          {shown.map((item) => (
            <ReviewRow key={item.id} item={item} />
          ))}
        </ul>
      )}
    </section>
  );
}

function ReviewRow({ item }: { item: ReviewItem }) {
  const client = useQueryClient();
  const [note, setNote] = useState("");
  const act = useMutation({
    mutationFn: (action: "resolve" | "escalate") => adminApi.act(item.id, action, note),
    onSuccess: () => client.invalidateQueries({ queryKey: ["admin", "review-queue"] }),
  });
  const status = REVIEW_STATUS[item.status];
  return (
    <li className="flex flex-col gap-2 py-3" aria-label={`${SOURCE[item.source]}: ${item.category}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${status.tone}`}>
          <span aria-hidden="true">{status.icon}</span> {status.word}
        </span>
        <span className="text-xs text-muted">{SOURCE[item.source]}</span>
        <span className="text-sm font-semibold break-words">{item.category}</span>
      </div>
      {item.summary ? (
        <p className="whitespace-pre-wrap break-words text-sm text-ink-soft">{item.summary}</p>
      ) : (
        item.source === "safety" && <p className="text-xs text-muted">No text is kept for refusals, only the category.</p>
      )}
      {item.user_note && <p className="text-sm break-words">User's note: {item.user_note}</p>}
      {item.note && <p className="text-sm text-muted break-words">Reviewer: {item.note}</p>}
      {item.status !== "resolved" && (
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <input
            aria-label={`Note for ${item.category}`}
            placeholder="Note (optional)"
            maxLength={1000}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="min-h-11 flex-1 rounded-xl border border-border bg-surface px-3 text-sm"
          />
          <button
            type="button"
            disabled={act.isPending}
            onClick={() => act.mutate("resolve")}
            className="min-h-11 rounded-xl bg-accent px-4 text-sm font-semibold text-white disabled:opacity-50"
          >
            Resolve
          </button>
          {item.status === "open" && (
            <button
              type="button"
              disabled={act.isPending}
              onClick={() => act.mutate("escalate")}
              className="min-h-11 rounded-xl border border-border px-4 text-sm font-medium disabled:opacity-50"
            >
              Escalate
            </button>
          )}
        </div>
      )}
      {act.error && <p role="alert" className="text-sm text-care-ink">{act.error.message}</p>}
    </li>
  );
}
