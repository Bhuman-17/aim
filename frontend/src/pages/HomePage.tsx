// HomePage.tsx — The daily briefing (docs/design/Main.dc.html → Home): a greeting, four stat cards,
// the Sunday check-in (Sunday to Tuesday, components/today/CheckinCard.tsx), "My life at a glance" (life areas + balance warning, components/today/LifeGlance.tsx), "Your day" (today's sessions and events), "Needs your attention", "Am I on track?" and a composer
// that hands the message to the chat. "Talk to AIm" shows only when the server says voice is on.
// Called by: App.tsx (route "/").  Calls: hooks/usePilotData.ts, hooks/useProgress.ts,
// hooks/useNotifications.ts, utils/briefing.ts.  Tested in: pages/HomePage.test.tsx.
// Every number here comes from the backend (progress, calendar, free slots); briefing.ts only counts.
import { PageHeader } from "../components/common/PageHeader";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { Animation } from "../components/common/Animation";
import { CheckinCard } from "../components/today/CheckinCard";
import { LifeGlance } from "../components/today/LifeGlance";
import { useNotifications } from "../hooks/useNotifications";
import { useCalendarRange, useMe } from "../hooks/usePilotData";
import { useProgress } from "../hooks/useProgress";
import {
  attention,
  dayTimeline,
  freeLeftToday,
  greeting,
  onTrack,
  stats,
  type Tone,
} from "../utils/briefing";
import { ListSkeleton } from "../components/common/Skeleton";

const TONE_TEXT: Record<Tone, string> = {
  neutral: "text-muted",
  good: "text-success-ink",
  warning: "text-warning-ink",
  danger: "text-danger-ink",
  accent: "text-accent-ink",
};

const TONE_BAR: Record<Tone, string> = {
  neutral: "bg-muted",
  good: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
  accent: "bg-accent",
};

const TONE_SOFT: Record<Tone, string> = {
  neutral: "border-border bg-surface",
  good: "border-success-line bg-success-soft",
  warning: "border-warning-line bg-warning-soft",
  danger: "border-danger-line bg-danger-soft",
  accent: "border-accent-line bg-accent-soft",
};

function startOfDay(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

const timeOf = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export function HomePage() {
  const now = useMemo(() => new Date(), []);
  const [dayStart, dayEnd] = useMemo(() => {
    const s = startOfDay(now);
    return [s, new Date(s.getTime() + 86_400_000)];
  }, [now]);

  const me = useMe();
  const progress = useProgress();
  const { items, freeSlots } = useCalendarRange(dayStart, dayEnd);
  const notes = useNotifications();
  const navigate = useNavigate();
  const [draft, setDraft] = useState("");

  const goals = progress.data?.goals ?? [];
  const thisWeek = progress.data?.weeks.at(-1);
  const free = freeLeftToday(freeSlots.data ?? [], now);
  const cards = stats(goals, thisWeek?.planned ?? 0, thisWeek?.actual ?? 0, free.minutes, now);
  const day = dayTimeline(items.data ?? [], goals, now);
  const todo = attention(goals, notes.data?.items ?? [], now);
  const track = onTrack(goals);
  const name = me.data?.display_name?.split(" ")[0];

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    navigate(`/plans/new?new=${Date.now()}`, { state: { message: text } });
  };

  return (
    <div className="flex min-w-0 flex-col gap-6 pb-16">
      <PageHeader
        eyebrow={`Today · ${now.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" })}`}
        title={`${greeting(now)}${name ? `, ${name}` : ""}`}
        hint="Your day, what needs you, and every part of your life in one place."
      />

      <section aria-label="At a glance" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {cards.map((c, i) => (
          <div key={c.label} className={`aim-up aim-d${Math.min(i + 1, 4)} rounded-2xl border border-border bg-surface p-4`}>
            <p className="text-xs font-semibold text-muted">{c.label}</p>
            <p className="font-display mt-1 text-2xl font-semibold text-ink">{c.value}</p>
            <p className={`mt-0.5 truncate text-xs ${TONE_TEXT[c.tone]}`}>{c.sub}</p>
          </div>
        ))}
      </section>

      {progress.data?.checkin && <CheckinCard checkin={progress.data.checkin} />}

      {progress.data && <LifeGlance areas={progress.data.areas ?? []} balance={progress.data.balance} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <section aria-labelledby="day-h" className="min-w-0 rounded-2xl border border-border bg-surface p-5">
          <div className="flex items-baseline justify-between">
            <h2 id="day-h" className="font-display text-lg font-semibold text-ink">
              Your day
            </h2>
            <Link to="/calendar" className="inline-flex min-h-11 items-center text-sm text-accent-ink">
              Open calendar
            </Link>
          </div>
          {items.isLoading ? (
            <div className="mt-3">
              <ListSkeleton rows={3} />
            </div>
          ) : day.length === 0 ? (
            <p className="mt-3 text-sm text-muted">
              Nothing on the calendar today.
              {free.minutes > 0 && free.from ? ` You're free from ${timeOf(free.from)}.` : ""}
            </p>
          ) : (
            <ol className="mt-3 flex flex-col">
              {day.map((d) => {
                const body = (
                  <>
                    <span className="w-14 flex-none pt-0.5 text-xs tabular-nums text-muted">{timeOf(d.time)}</span>
                    <span
                      aria-hidden="true"
                      className={`mt-1.5 h-2.5 w-2.5 flex-none rounded-full ${
                        d.state === "done"
                          ? "bg-success"
                          : d.state === "now"
                            ? "aim-now bg-accent"
                            : d.state === "missed"
                              ? "bg-danger"
                              : d.isEvent
                                ? "bg-border-strong"
                                : "bg-accent-line"
                      }`}
                    />
                    <span className="min-w-0">
                      <span className={`block truncate text-sm font-medium ${d.state === "done" ? "text-muted line-through" : "text-ink"}`}>
                        {d.title}
                      </span>
                      <span className="block truncate text-xs text-muted">
                        {d.sub}
                        {d.state === "now" ? " · now" : d.state === "missed" ? " · missed" : ""}
                      </span>
                    </span>
                  </>
                );
                return (
                  <li key={d.id}>
                    {d.goalId ? (
                      <Link to={`/plans/${d.goalId}`} className="flex min-h-11 gap-3 rounded-lg px-1 py-2 no-underline hover:bg-routine">
                        {body}
                      </Link>
                    ) : (
                      <div className="flex min-h-11 gap-3 px-1 py-2">{body}</div>
                    )}
                  </li>
                );
              })}
            </ol>
          )}
        </section>

        <div className="flex min-w-0 flex-col gap-6">
          <section aria-labelledby="att-h" className="rounded-2xl border border-border bg-surface p-5">
            <h2 id="att-h" className="font-display text-lg font-semibold text-ink">
              Needs your attention
            </h2>
            {todo.length === 0 ? (
              <p className="mt-3 text-sm text-muted">All clear. Nothing needs you right now.</p>
            ) : (
              <ul className="mt-3 flex flex-col gap-2">
                {todo.map((a) => (
                  <li key={a.id} className={`rounded-xl border p-3 ${TONE_SOFT[a.tone]}`}>
                    <p className="text-sm font-semibold text-ink">{a.title}</p>
                    <p className="mt-0.5 text-xs text-ink-soft">{a.body}</p>
                    <Link to={a.to} className={`mt-1.5 inline-flex min-h-11 items-center text-sm font-semibold ${TONE_TEXT[a.tone]}`}>
                      {a.cta}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="track-h" className="rounded-2xl border border-border bg-surface p-5">
            <h2 id="track-h" className="font-display text-lg font-semibold text-ink">
              Am I on track?
            </h2>
            {track.length === 0 ? (
              <div className="mt-3 flex items-center gap-3">
                <Animation name="runner" className="h-16 w-16 flex-none" />
                <p className="text-sm text-muted">No active goals yet. Tell AIm what you're aiming for.</p>
              </div>
            ) : (
              <ul className="mt-3 flex flex-col gap-1">
                {track.map((t) => (
                  <li key={t.goalId}>
                    <Link to={`/plans/${t.goalId}`} className="block rounded-lg p-2 no-underline hover:bg-routine">
                      <span className="flex items-baseline justify-between gap-2">
                        <span className="truncate text-sm font-medium text-ink">{t.title}</span>
                        <span className={`flex-none text-xs font-semibold ${TONE_TEXT[t.tone]}`}>
                          {t.status} · {t.percent}%
                        </span>
                      </span>
                      <span
                        className="mt-1.5 block h-1.5 overflow-hidden rounded-full bg-routine"
                        role="progressbar"
                        aria-valuenow={t.percent}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-label={`${t.title} progress`}
                      >
                        <span className={`aim-bar block h-full rounded-full ${TONE_BAR[t.tone]}`} style={{ width: `${t.percent}%` }} />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>

      <form onSubmit={submit} className="flex flex-col gap-2 rounded-2xl border border-border-strong bg-surface p-3 sm:flex-row sm:items-center">
        <label htmlFor="home-composer" className="sr-only">
          Message AIm
        </label>
        <input
          id="home-composer"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="What's your AIm? A new goal, or a change to today…"
          className="min-h-11 flex-1 rounded-xl bg-transparent px-2 text-sm text-ink outline-none"
        />
        <div className="flex gap-2">
          {me.data?.voice_enabled && (
            <button type="button" className="min-h-11 rounded-xl border border-border-strong px-4 text-sm font-semibold text-ink-soft" onClick={() => navigate("/plans/new?voice=1")}>
              Talk to AIm
            </button>
          )}
          <button type="submit" disabled={!draft.trim()} className="min-h-11 flex-1 rounded-xl bg-accent px-5 text-sm font-semibold text-white disabled:opacity-50 sm:flex-none">
            Send
          </button>
        </div>
      </form>

      <Link
        to="/plans/new"
        aria-label="Ask AIm"
        className="aim-float fixed bottom-24 right-4 z-20 flex h-14 w-14 items-center justify-center rounded-full bg-accent text-white shadow-lg lg:bottom-8 lg:right-8"
      >
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </svg>
      </Link>
    </div>
  );
}
