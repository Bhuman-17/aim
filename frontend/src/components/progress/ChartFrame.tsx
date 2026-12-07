// ChartFrame.tsx — A chart card: title, one-line subtitle, legend, the chart inside an ErrorBoundary,
// and a "Show as table" view (so no number depends on seeing colour or hovering).
// Called by: components/progress/BurndownChart.tsx, PlannedActualChart.tsx, StepProgressList.tsx.
// Tested in: pages/DashboardPage.test.tsx.
import type { ReactNode } from "react";
import { ErrorBoundary } from "../common/ErrorBoundary";

export interface LegendItem {
  label: string;
  color: string;
  dashed?: boolean;
}

interface Props {
  title: string;
  subtitle?: string;
  legend?: LegendItem[];
  table?: { head: string[]; rows: (string | number)[][] };
  children: ReactNode;
}

export function ChartFrame({ title, subtitle, legend, table, children }: Props) {
  return (
    <section aria-label={title} className="flex min-w-0 flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <div>
          <h2 className="font-semibold">{title}</h2>
          {subtitle && <p className="text-sm text-muted">{subtitle}</p>}
        </div>
        {legend && legend.length > 1 && (
          <ul className="flex gap-4 text-sm text-muted" aria-label="Legend">
            {legend.map((item) => (
              <li key={item.label} className="flex items-center gap-2">
                <svg aria-hidden="true" width="18" height="8">
                  <line
                    x1="1"
                    y1="4"
                    x2="17"
                    y2="4"
                    stroke={item.color}
                    strokeWidth="3"
                    strokeLinecap="round"
                    strokeDasharray={item.dashed ? "4 4" : undefined}
                  />
                </svg>
                {item.label}
              </li>
            ))}
          </ul>
        )}
      </header>
      <ErrorBoundary fallback={<p role="alert" className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">This chart couldn't load.</p>}>
        {children}
      </ErrorBoundary>
      {table && table.rows.length > 0 && (
        <details className="text-sm">
          <summary className="min-h-11 cursor-pointer content-center text-muted">Show as table</summary>
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="text-muted">
                <tr>
                  {table.head.map((h) => (
                    <th key={h} scope="col" className="py-1 pr-3 font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((row, i) => (
                  <tr key={i} className="border-t border-border">
                    {row.map((cell, j) => (
                      <td key={j} className="py-1 pr-3 tabular-nums">
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  );
}
