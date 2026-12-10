// BookAndBudget.tsx — The "Book and do" links and the budget split of a plan, shown on the plan
// preview and again on the Goal page after approval (saved with the goal, migration 0013).
// Called by: components/chat/PlanPreviewCard.tsx, pages/GoalDetailPage.tsx.  Calls: nothing.
// Tested in: pages/ChatPage.test.tsx, pages/GoalDetailPage.test.tsx.
// Every amount comes from skills/budget.py (the user's own total, a fixed split), never from the model.
import type { PlanBudget, PlanLink } from "../../types/api";

export function BookLinks({
  links,
  heading: Heading = "h3",
}: {
  links: PlanLink[];
  heading?: "h2" | "h3";
}) {
  if (links.length === 0) return null;
  return (
    <section aria-label="Book and do">
      <Heading className="text-sm font-semibold">Book and do</Heading>
      <ul className="mt-1 flex flex-wrap gap-2">
        {links.map((l) => (
          <li key={l.url} className="max-w-full">
            <a
              href={l.url}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex min-h-11 max-w-full items-center rounded-xl border border-border px-3 text-sm break-words text-accent-ink hover:border-accent"
            >
              {l.label} ↗
            </a>
          </li>
        ))}
      </ul>
      <p className="mt-1 text-xs text-muted">
        Links open other sites. Nothing is booked or paid for by AIm.
      </p>
    </section>
  );
}

export function BudgetSplit({
  budget,
  heading: Heading = "h3",
}: {
  budget: PlanBudget | null | undefined;
  heading?: "h2" | "h3";
}) {
  if (!budget || budget.lines.length === 0) return null;
  return (
    <section aria-label="Budget">
      <Heading className="text-sm font-semibold">
        Budget · ₹{budget.total_inr.toLocaleString("en-IN")}
        {budget.per_person ? " per person" : ""}
      </Heading>
      <ul className="mt-1 flex flex-col gap-1 text-sm">
        {budget.lines.map((b) => (
          <li key={b.label} className="flex justify-between gap-3">
            <span className="text-ink-soft">
              {b.label} <span className="text-muted">({b.percent}%)</span>
            </span>
            <span className="tabular-nums">
              ₹{b.amount_inr.toLocaleString("en-IN")}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-1 text-xs text-muted">
        A rough split of your own number, not a quote.
      </p>
    </section>
  );
}
