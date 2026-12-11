// PageHeader.tsx — The top of every page: an optional small line above (e.g. the date), the title, and
// ONE line explaining what the page is for (docs/design/v2: "Every page has a one-line explanation
// under its title"), with room for actions on the right. Fades up on load (not with reduced motion).
// Called by: every page.  Calls: nothing.  Tested in: components/layout/AppLayout.test.tsx.
import type { ReactNode } from "react";

interface Props {
  title: ReactNode;
  hint: ReactNode;
  eyebrow?: ReactNode;
  actions?: ReactNode;
}

export function PageHeader({ title, hint, eyebrow, actions }: Props) {
  return (
    <header className="aim-up flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        {eyebrow && <p className="text-[13px] text-muted">{eyebrow}</p>}
        <h1 className="mt-1 font-display text-[28px] leading-tight font-semibold text-ink lg:text-[34px]">{title}</h1>
        <p className="mt-1.5 text-[15px] text-ink-soft" data-testid="page-hint">
          {hint}
        </p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}
