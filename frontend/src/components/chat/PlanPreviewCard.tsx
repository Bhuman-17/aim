// PlanPreviewCard.tsx — The plan before it is booked: needed vs free time, ordered steps with
// sources, "Book and do" links, the budget split, first sessions, care note, then the AI-generated
// line directly above "Approve and add to calendar". A picture (Unsplash, credited, or an
// illustration) heads the card when the backend found one.
// Called by: pages/ChatPage.tsx.  Calls: components/notes/NoteCitation.tsx, ./BookAndBudget.tsx, ./FeedbackButtons.tsx (a kept PDF opens at the page).
// Tested in: pages/ChatPage.test.tsx, components/chat/NotesPicker.test.tsx.
// Every number here comes from the backend skills (plan_service), never from the model.
import { useState } from "react";
import { PLAN_PREVIEW_LINE } from "../../content/disclaimers";
import type { PlanImage, PlanPreview } from "../../types/api";
import { NoteCitation } from "../notes/NoteCitation";
import { BookLinks, BudgetSplit } from "./BookAndBudget";
import { FeedbackButtons } from "./FeedbackButtons";
import { formatDay, formatTime } from "../../utils/time";

interface Props {
  plan: PlanPreview;
  disabled?: boolean;
  onApprove: () => void;
  onChange: (feedback: string) => void;
}

const hours = (minutes: number) => {
  if (minutes > 0 && minutes < 60) return `${minutes} min`;
  const h = minutes / 60;
  return `${Number.isInteger(h) ? h : h.toFixed(1)} h`;
};

const OPTION_TEXT: Record<string, string> = {
  more_time: "Free up more hours (Settings → day start/end, or more sessions a day)",
  later_date: "Choose a later date",
  drop_optional: "Drop the optional steps",
};

export function PlanPreviewCard({ plan, disabled, onApprove, onChange }: Props) {
  const [changing, setChanging] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [photoFailed, setPhotoFailed] = useState(false);
  const share = plan.available_minutes ? Math.min(1, plan.needed_minutes / plan.available_minutes) : 1;
  const tripDays = new Set((plan.trip_days ?? []).map((d) => d.step_position)); // events, not hours of work
  const feas = plan.feasibility && plan.feasibility.label !== "realistic" ? plan.feasibility : null;
  const links = plan.links ?? [];

  return (
    <article aria-label="Plan preview" className="flex flex-col gap-4 overflow-hidden rounded-2xl border border-border bg-surface p-4 sm:p-5">
      {plan.image && (
        <figure className="-mx-4 -mt-4 sm:-mx-5 sm:-mt-5">
          <img
            src={photoFailed && plan.image.fallback_url ? plan.image.fallback_url : plan.image.url}
            alt={plan.image.alt}
            loading="lazy"
            className="h-36 w-full bg-routine object-cover"
            onError={() => setPhotoFailed(true)}
          />
          {!photoFailed && plan.image.credit_name && plan.image.credit_url && (
            <figcaption className="px-4 pt-1 text-[11px] text-muted sm:px-5">
              <PhotoCredit name={plan.image.credit_name} url={plan.image.credit_url} />
            </figcaption>
          )}
        </figure>
      )}
      <header>
        <p className="text-xs uppercase tracking-wide text-muted">Your plan · until {formatDay(plan.ends_on)}</p>
        {plan.checking && (
          <p role="status" className="aim-shim mt-1 inline-block rounded-full bg-accent-soft px-3 py-1 text-xs font-medium text-accent-ink">
            Checking sources and safety…
          </p>
        )}
        {plan.improved && (
          <p className="mt-1 inline-block rounded-full bg-success-soft px-3 py-1 text-xs font-medium text-success-ink">
            ✓ Improved: the check fixed a few steps
          </p>
        )}
        <h2 className="text-xl font-semibold">{plan.title}</h2>
        {plan.summary && <p className="mt-1 text-sm text-muted">{plan.summary}</p>}
      </header>

      {plan.needed_minutes > 0 && (
        <section aria-label="Time needed">
          <div className="flex justify-between text-sm">
            <span>Needs {hours(plan.needed_minutes)}</span>
            <span className="text-muted">You have {hours(plan.available_minutes)} free</span>
          </div>
          <div className="mt-1 h-2 overflow-hidden rounded-full bg-routine" role="presentation">
            <div className={`h-full ${plan.fits ? "bg-success" : "bg-care-ink"}`} style={{ width: `${share * 100}%` }} />
          </div>
          {plan.fits ? (
            <p className="mt-2 rounded-lg bg-success-soft px-3 py-2 text-sm text-success-ink">Fits in your free time.</p>
          ) : (
            <div className="mt-2 rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
              <p>Doesn't fit: {hours(plan.leftover_minutes)} won't get booked. You could:</p>
              <ul className="ml-5 list-disc">
                {plan.options.map((o) => (
                  <li key={o}>{OPTION_TEXT[o] ?? o}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {feas && (
        <section aria-label="Is it realistic?" className="rounded-lg border border-warning-line bg-warning-soft px-3 py-2 text-sm text-warning-ink">
          <p className="font-semibold">{feas.label === "unrealistic" ? "This looks unrealistic" : "This is at risk"}</p>
          {feas.reasons.length > 0 && (
            <ul className="ml-5 list-disc">
              {feas.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          )}
          {feas.fix && <p className="mt-1">{feas.fix}</p>}
        </section>
      )}
      {plan.feasibility?.wellbeing && (
        <p role="note" className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
          {plan.feasibility.wellbeing}
        </p>
      )}

      <ol className="flex flex-col gap-3">
        {plan.steps.map((s) => (
          <li key={s.position} className="flex gap-3">
            <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-soft text-xs font-semibold text-accent-ink">
              {s.position}
            </span>
            <div className="min-w-0 flex-1">
              {s.image && <DayPhoto image={s.image} />}
              <p className="font-medium">
                {s.title}
                {s.optional && <span className="ml-2 text-xs text-muted">(optional)</span>}
              </p>
              <p className="text-sm text-muted">{s.description}</p>
              <p className="mt-1 flex flex-wrap gap-x-3 text-xs text-muted">
                {plan.plan_shape !== "routine" && <span>{tripDays.has(s.position) ? "Whole day" : hours(s.est_minutes)}</span>}
                {s.latest_by && <span>by {formatDay(s.latest_by)}</span>}
                {s.source_ref?.kind === "document" ? (
                  <NoteCitation className="text-accent-ink" documentId={s.source_ref.document_id} page={s.source_ref.page}>
                    Your notes · {s.source_ref.title ? `${s.source_ref.title.slice(0, 40)}, ` : ""}p. {s.source_ref.page}
                  </NoteCitation>
                ) : s.source_ref?.url ? (
                  <a className="text-accent underline" href={s.source_ref.url} target="_blank" rel="noreferrer noopener">
                    Source{s.source_ref.title ? `: ${s.source_ref.title.slice(0, 40)}` : ""}
                  </a>
                ) : (
                  <span className="text-care-ink">No source found</span>
                )}
              </p>
            </div>
          </li>
        ))}
      </ol>

      <BookLinks links={links} />
      <BudgetSplit budget={plan.budget} />

      {plan.trip_days && plan.trip_days.length > 0 && (
        <section aria-label="Your trip days">
          <h3 className="text-sm font-semibold">Your trip days (added as whole days to your calendar)</h3>
          <ul className="mt-1 flex flex-col gap-1 text-sm">
            {plan.trip_days.map((d) => (
              <li key={d.step_position} className="rounded-lg bg-accent-soft px-3 py-2 text-accent-ink">
                {formatDay(`${d.day}T12:00:00`)} · {d.title}
              </li>
            ))}
          </ul>
        </section>
      )}

      {plan.sessions.length > 0 && (
        <section aria-label="First sessions">
          <h3 className="text-sm font-semibold">First sessions ({plan.sessions.length} in total)</h3>
          <ul className="mt-1 flex flex-col gap-1 text-sm">
            {plan.sessions.slice(0, 3).map((s) => (
              <li key={s.starts_at} className="rounded-lg bg-accent-soft px-3 py-2 text-accent-ink">
                {formatDay(s.starts_at)}, {formatTime(s.starts_at)}–{formatTime(s.ends_at)} · {s.title}
              </li>
            ))}
          </ul>
        </section>
      )}

      {plan.care_note && (
        <p role="note" className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
          {plan.care_note}
        </p>
      )}
      {plan.notes && plan.notes.length > 0 && (
        <section aria-label="Good to know" className="rounded-lg border border-border px-3 py-2 text-sm">
          <h3 className="font-medium">Good to know</h3>
          <ul className="mt-1 flex list-disc flex-col gap-1 pl-5">
            {plan.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </section>
      )}
      {plan.flags.length > 0 && (
        <ul className="text-xs text-care-ink">
          {plan.flags.map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>
      )}

      <p className="text-center text-xs text-muted">{PLAN_PREVIEW_LINE}</p>
      {changing ? (
        <form
          className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(e) => {
            e.preventDefault();
            if (feedback.trim()) onChange(feedback.trim());
          }}
        >
          <input
            autoFocus
            maxLength={1000}
            aria-label="What should change?"
            placeholder="e.g. fewer steps, lighter weekends"
            className="min-h-11 flex-1 rounded-xl border border-border px-3"
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setChanging(false)}
          />
          <button disabled={disabled || !feedback.trim()} className="min-h-11 rounded-xl bg-accent px-5 text-white disabled:opacity-50">
            Send
          </button>
        </form>
      ) : (
        <div className="flex flex-col gap-2 sm:flex-row">
          <button
            disabled={disabled || plan.checking}
            onClick={onApprove}
            className="min-h-11 flex-1 rounded-xl bg-accent px-5 font-medium text-white disabled:opacity-50"
          >
            Approve and add to calendar
          </button>
          <button
            disabled={disabled}
            onClick={() => setChanging(true)}
            className="min-h-11 flex-1 rounded-xl border border-border px-5 font-medium disabled:opacity-50"
          >
            Change something
          </button>
        </div>
      )}
      <FeedbackButtons kind="plan" excerpt={planExcerpt(plan)} />
    </article>
  );
}

/** What a 👎 shares with reviewers: the plan as the user saw it (title, summary, steps), no personal data. */
export function planExcerpt(plan: PlanPreview): string {
  const steps = plan.steps.map((s) => `${s.position}. ${s.title}`).join("\n");
  return [plan.title, plan.summary, steps].join("\n");
}

const UNSPLASH = "https://unsplash.com/?utm_source=aim&utm_medium=referral";

/** Unsplash's attribution: "Photo by <photographer> on Unsplash", both linked. */
export function PhotoCredit({ name, url }: { name: string; url: string }) {
  return (
    <>
      Photo by{" "}
      <a href={url} target="_blank" rel="noreferrer noopener" className="underline">
        {name}
      </a>{" "}
      on{" "}
      <a href={UNSPLASH} target="_blank" rel="noreferrer noopener" className="underline">
        Unsplash
      </a>
    </>
  );
}

/** A day card's photo; if it doesn't load it simply goes away (the step still reads fine). */
function DayPhoto({ image }: { image: PlanImage }) {
  const [failed, setFailed] = useState(false);
  if (failed) return null;
  return (
    <figure className="mb-2">
      <img src={image.url} alt={image.alt} loading="lazy" className="h-24 w-full rounded-lg bg-routine object-cover" onError={() => setFailed(true)} />
      {image.credit_name && image.credit_url && (
        <figcaption className="pt-0.5 text-[11px] text-muted">
          <PhotoCredit name={image.credit_name} url={image.credit_url} />
        </figcaption>
      )}
    </figure>
  );
}
