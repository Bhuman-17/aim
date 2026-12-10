// EmptyState.tsx — The friendly "nothing here yet" panel every screen uses: a short title, one line on
// what this screen will show, and the one thing to do next (a link). The runner animation is optional.
// Called by: pages (Goals, Calendar, Progress, Teams, Notes, Chats).  Calls: common/Animation.tsx.
// Tested in: components/onboarding/Welcome.test.tsx (with the onboarding), e2e/onboarding.spec.ts.
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Animation } from "./Animation";

interface Props {
  title: string;
  children: ReactNode;
  action?: { to: string; label: string };
  animated?: boolean;
}

export function EmptyState({ title, children, action, animated = false }: Props) {
  return (
    <section aria-label={title} className="flex flex-col items-start gap-3 rounded-2xl border border-dashed border-border bg-surface p-5 sm:flex-row sm:items-center">
      {animated && <Animation name="runner" className="h-14 w-14 flex-none" />}
      <div className="min-w-0 flex-1">
        <p className="font-medium text-ink">{title}</p>
        <p className="text-sm text-muted">{children}</p>
      </div>
      {action && (
        <Link
          to={action.to}
          className="inline-flex min-h-11 shrink-0 items-center rounded-xl bg-accent px-4 text-sm font-semibold text-white no-underline"
        >
          {action.label}
        </Link>
      )}
    </section>
  );
}
