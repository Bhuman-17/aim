// LandingPage.tsx — The public page before sign-in (docs/design/Landing.dc.html): hero with a live
// plan card, what AIm plans, the six life areas ("One buddy for every side of your life"), how it works, and why it can be trusted. "Sign in" / "Start planning
// free" call onSignIn (Auth0 login in auth0 mode; in local mode it simply opens the app). "Explore a
// demo" (when VITE_DEMO_ENABLED=true and AuthGate passes onDemo) opens the read-only demo account.
// Called by: auth/AuthGate.tsx (signed out), App.tsx (route /welcome, to review it in local mode).
// Calls: auth/demo.ts (startDemo) for "Explore a demo"; otherwise static copy.  Tested in: pages/LandingPage.test.tsx, by hand at 390 / 1280 px.
import { useState } from "react";
import { demoEnabled, startDemo, type DemoSession } from "../auth/demo";
import { AimMark, AimWordmark } from "../components/brand/AimLogo";
import { AREA_COLOURS, AREAS, DEFAULT_AREA_NAMES } from "../content/areas";
import { LegalLinks } from "./LegalPage";

const steps = [
  { t: "Operating systems: deadlocks", when: "Mon 6 pm", done: true },
  { t: "DBMS practice set 4", when: "Tue 9 pm", done: true },
  { t: "Full mock test 2", when: "Sat 10 am", done: false, next: true },
  { t: "Weak topics revision", when: "Sun 5 pm", done: false },
];

const uses = [
  { icon: "TR", title: "Trips", body: "Day-by-day itinerary, visa steps, budget and booking links with your dates.", example: "“Dubai with family, 25–31 Dec”", tone: "bg-warning-soft text-[#9A3412]" },
  { icon: "EX", title: "Exams", body: "Syllabus split into sessions, mock tests and revision before the big day.", example: "“Clear GATE CSE by February”", tone: "bg-accent-soft text-accent-ink" },
  { icon: "FT", title: "Fitness", body: "A routine that progresses safely and fits around your week.", example: "“Run 5K in 8 weeks”", tone: "bg-success-soft text-[#065F46]" },
  { icon: "PR", title: "Projects", body: "Milestones, hours and deadlines, shared with your team.", example: "“Ship the side project by month-end”", tone: "bg-[#F5F3FF] text-[#5B21B6]" },
  { icon: "EV", title: "Events", body: "Guest lists, vendors and tasks split across the family.", example: "“Mom’s 60th birthday party”", tone: "bg-danger-soft text-danger-ink" },
  { icon: "HB", title: "Habits", body: "Small daily steps with streaks and weekly check-ins.", example: "“Read 20 pages a day”", tone: "bg-routine text-ink-soft" },
];

const areaExamples: Record<(typeof AREAS)[number], string> = {
  office: "Q4 client deliverable",
  learning: "GATE CSE by February",
  travel: "Dubai, 25–31 Dec",
  fitness: "Couch to 5K",
  family: "Mom’s 60th birthday",
  personal: "Read 20 pages a day",
};

const how = [
  { n: "01", title: "Say your goal", body: "One sentence. AIm picks up dates, budget and people, and asks only what’s missing." },
  { n: "02", title: "Get a real plan", body: "Specialist agents research, plan and critique it. Steps come with time, cost and links." },
  { n: "03", title: "It fills your calendar", body: "Sessions land in your free slots around everything you already have." },
  { n: "04", title: "It adapts with you", body: "Busy, sick or behind? AIm re-plans, shows what moved, and you can undo." },
];

const trust = [
  { title: "Real links only", body: "Every link is a real search page or a cited source. Never invented." },
  { title: "Busy, never what", body: "Teammates see when you’re free, not your personal plans." },
  { title: "You approve changes", body: "Every re-plan shows what moves, with one-tap undo." },
  { title: "Your notes, cited", body: "Answers from your PDFs point to the exact page." },
];

const primary = "inline-flex min-h-11 items-center rounded-xl bg-accent px-6 py-3 font-semibold text-white hover:bg-accent-ink";
const secondary = "inline-flex min-h-11 items-center rounded-xl border border-border-strong px-6 py-3 font-semibold text-ink hover:bg-accent-soft";

export function LandingPage({ onSignIn, onDemo }: { onSignIn: () => void; onDemo?: (demo: DemoSession) => void }) {
  const [demoState, setDemoState] = useState<{ busy: boolean; error: string | null }>({ busy: false, error: null });
  const openDemo = async () => {
    setDemoState({ busy: true, error: null });
    try {
      const demo = await startDemo();
      onDemo?.(demo);
    } catch (e) {
      setDemoState({ busy: false, error: e instanceof Error ? e.message : "The demo isn't available right now." });
    }
  };
  return (
    <div className="min-h-dvh bg-[#FBFBFE] text-ink">
      <header className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-3 px-5 py-5 sm:px-7">
        <span className="flex items-center gap-2">
          <AimMark size={34} />
          <AimWordmark className="text-xl" />
        </span>
        <nav aria-label="Site" className="flex flex-wrap items-center gap-4 text-sm sm:gap-6">
          <a href="#how" className="hidden text-ink-soft no-underline hover:text-accent sm:inline">How it works</a>
          <a href="#uses" className="hidden text-ink-soft no-underline hover:text-accent sm:inline">What it plans</a>
          <a href="#trust" className="hidden text-ink-soft no-underline hover:text-accent sm:inline">Privacy</a>
          <button type="button" onClick={onSignIn} className="min-h-11 rounded-xl border border-border-strong px-4 font-semibold">
            Sign in
          </button>
        </nav>
      </header>

      <section className="mx-auto flex max-w-[1200px] flex-wrap items-center gap-12 px-5 pb-16 pt-8 sm:px-7 lg:pt-12">
        <div className="min-w-0 flex-[1_1_460px]">
          <span className="aim-up inline-block rounded-full bg-accent-soft px-3 py-1.5 text-sm font-semibold text-accent-ink">
            Your AI planning buddy
          </span>
          <h1 className="aim-up aim-d1 mt-4 text-4xl font-bold leading-[1.05] tracking-tight sm:text-6xl">
            Your ambitions. Your time. One intelligent buddy.
          </h1>
          <p className="aim-up aim-d2 mt-5 max-w-[540px] text-lg leading-relaxed text-[#4A4E6A]">
            Tell AIm a goal in one sentence. It builds a realistic plan, fits it into your calendar, finds the links
            you need, and re-plans when life gets in the way.
          </p>
          <div className="aim-up aim-d3 mt-7 flex flex-wrap gap-3">
            <button type="button" onClick={onSignIn} className={primary}>
              Start planning free
            </button>
            {demoEnabled && onDemo ? (
              <button type="button" onClick={() => void openDemo()} disabled={demoState.busy} className={secondary}>
                {demoState.busy ? "Opening the demo…" : "Explore a demo"}
              </button>
            ) : (
              <a href="#how" className={secondary}>
                See how it works
              </a>
            )}
          </div>
          {demoState.error && (
            <p role="alert" className="mt-3 text-sm text-care-ink">
              {demoState.error}
            </p>
          )}
          <p className="mt-6 font-display text-xl font-semibold">
            What’s your <span className="text-accent">AI</span>m?
          </p>
        </div>

        <div className="flex min-w-0 flex-[1_1_420px] justify-center">
          <div className="aim-float w-full max-w-[440px] rounded-[20px] border border-border bg-surface p-5 shadow-[0_24px_60px_rgba(79,70,229,0.14)]">
            <p className="text-xs text-muted">Goal</p>
            <p className="mt-0.5 font-display text-xl font-bold">Clear GATE CSE by February</p>
            <ul className="mt-4 flex flex-col gap-2.5">
              {steps.map((s) => (
                <li key={s.t} className="flex items-center gap-3 rounded-xl border border-line px-3 py-2.5">
                  <span
                    aria-hidden="true"
                    className={`flex h-[22px] w-[22px] flex-none items-center justify-center rounded-full text-white ${
                      s.done ? "bg-success" : s.next ? "bg-accent" : "bg-[#C9CCDD]"
                    }`}
                  >
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                      <path d="M5 12l5 5L20 7" />
                    </svg>
                  </span>
                  <span className="flex-1 text-sm font-medium">{s.t}</span>
                  <span className="text-xs text-muted">{s.when}</span>
                </li>
              ))}
            </ul>
            <div className="mt-4 flex items-center gap-2.5 overflow-hidden rounded-xl bg-warning-soft p-3">
              <span className="flex-none text-sm font-semibold text-[#9A3412]">Busy now</span>
              <span className="rounded-lg border border-[#FED7AA] bg-surface px-2.5 py-1.5 text-xs text-[#9A3412]">
                DBMS set 4 → 9 pm
              </span>
            </div>
          </div>
        </div>
      </section>

      <section id="uses" className="bg-surface py-16">
        <div className="mx-auto max-w-[1200px] px-5 sm:px-7">
          <h2 className="text-3xl font-bold">Plans for every kind of goal</h2>
          <p className="mt-2 text-muted">Plans that know your calendar, your budget and your pace.</p>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {uses.map((u, i) => (
              <div key={u.title} className={`aim-up aim-d${(i % 3) + 1} rounded-2xl border border-border p-5`}>
                <div className={`flex h-10 w-10 items-center justify-center rounded-xl text-sm font-bold ${u.tone}`}>{u.icon}</div>
                <p className="mt-3 font-display text-lg font-semibold">{u.title}</p>
                <p className="mt-1 text-sm text-ink-soft">{u.body}</p>
                <p className="mt-3 text-sm text-muted">{u.example}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="areas" aria-labelledby="areas-h" className="mx-auto max-w-[1200px] px-5 py-16 sm:px-7">
        <h2 id="areas-h" className="text-3xl font-bold">One buddy for every side of your life</h2>
        <p className="mt-2 max-w-2xl text-ink-soft">Work, study, fitness, travel: one buddy plans it all, and balances it for you.</p>
        <ul className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {AREAS.map((a, i) => (
            <li
              key={a}
              className={`aim-up aim-d${(i % 4) + 1} flex flex-col gap-1 rounded-2xl border p-4`}
              style={{ background: AREA_COLOURS[a].bg, borderColor: AREA_COLOURS[a].main }}
            >
              <span className="flex items-center gap-2 font-semibold" style={{ color: AREA_COLOURS[a].ink }}>
                <span aria-hidden className="size-2.5 rounded-full" style={{ background: AREA_COLOURS[a].main }} />
                {DEFAULT_AREA_NAMES[a]}
              </span>
              <span className="text-sm" style={{ color: AREA_COLOURS[a].ink }}>
                “{areaExamples[a]}”
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-muted">When one area takes over your week, AIm says so and offers to move things, and nothing changes until you approve.</p>
      </section>

      <section id="how" className="mx-auto max-w-[1200px] px-5 py-16 sm:px-7">
        <h2 className="text-3xl font-bold">How it works</h2>
        <ol className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {how.map((h) => (
            <li key={h.n} className="rounded-2xl border border-border bg-surface p-5">
              <p className="font-display text-2xl font-bold text-accent">{h.n}</p>
              <p className="mt-2 font-semibold">{h.title}</p>
              <p className="mt-1 text-sm text-ink-soft">{h.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="trust" className="bg-accent-ink py-16 text-white">
        <div className="mx-auto flex max-w-[1200px] flex-wrap gap-10 px-5 sm:px-7">
          <div className="flex-[1_1_320px]">
            <h2 className="text-3xl font-bold">Built to be trusted</h2>
            <p className="mt-2 text-[#C7D2FE]">
              AIm only plans with what you share, and you can see or delete what it remembers.
            </p>
          </div>
          <div className="grid flex-[2_1_480px] gap-4 sm:grid-cols-2">
            {trust.map((t) => (
              <div key={t.title} className="rounded-2xl bg-white/10 p-5">
                <p className="font-semibold">{t.title}</p>
                <p className="mt-1 text-sm text-[#E0E7FF]">{t.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="mx-auto flex max-w-[1200px] flex-wrap justify-between gap-2 px-5 py-8 text-sm text-muted sm:px-7">
        <span className="inline-flex min-h-11 items-center">© 2026 AIm</span>
        <LegalLinks />
        <span className="inline-flex min-h-11 items-center">Plans are AI-generated and may be wrong: you decide what to follow.</span>
      </footer>
    </div>
  );
}
