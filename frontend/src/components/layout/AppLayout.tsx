// AppLayout.tsx — The frame around every page (docs/design/v2): a sidebar with "+ New plan", the four
// main sections (Today · Plans · Calendar · Insights, each with its one-line hint), MORE → Library, and a
// profile card whose menu holds You and settings, Operations (admins/reviewers only) and Sign out.
// Laptops (≥1024 px): the sidebar is always there. Phones: a top bar (menu, logo, bell) that opens the
// same sidebar as a drawer, plus bottom tabs: Today, Plans, Calendar, Insights, More (opens the drawer).
// There is no separate Chat tab: each plan owns its conversation, and "New plan" starts one.
// Teams are hidden unless the server says teams_enabled (TEAMS_ENABLED).
// Called by: App.tsx.  Calls: hooks/usePilotData.ts (me), auth/session.ts, content/pages.ts,
// components/notifications/NotificationsBell.tsx, utils/prefetch.ts.  Tested in: components/layout/AppLayout.test.tsx.
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { canSignOut, signOut } from "../../auth/session";
import { LIBRARY, MAIN_PAGES, OPERATIONS, YOU, newPlanPath } from "../../content/pages";
import { useMe } from "../../hooks/usePilotData";
import { usePrefetch } from "../../utils/prefetch";
import { AimMark, AimWordmark } from "../brand/AimLogo";
import { NotificationsBell } from "../notifications/NotificationsBell";

const side = ({ isActive }: { isActive: boolean }) =>
  `block min-h-11 rounded-[10px] px-3 py-2 no-underline ${isActive ? "bg-accent-soft text-[#312E81]" : "text-ink hover:bg-routine"}`;

const tab = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 flex-1 flex-col items-center justify-center rounded-xl px-1 text-[13px] no-underline ${
    isActive ? "bg-accent-soft font-semibold text-accent-ink" : "text-muted"
  }`;

function roleBadge(roles: string[] | undefined, isAdmin?: boolean, isReviewer?: boolean): string | null {
  if (isAdmin) return roles?.find((r) => r.startsWith("admin")) ?? "admin";
  if (isReviewer) return roles?.find((r) => r.startsWith("reviewer")) ?? "reviewer";
  return null;
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const me = useMe();
  const navigate = useNavigate();
  const prefetch = usePrefetch();
  const staff = me.data?.is_admin || me.data?.is_reviewer;
  const name = me.data?.display_name || "You"; // never the email (it may carry a +tag)
  const badge = roleBadge(me.data?.roles, me.data?.is_admin, me.data?.is_reviewer);

  return (
    <div className="flex h-full flex-col gap-1 px-3.5 py-5">
      <div className="flex items-center gap-2.5 px-2 pb-3.5">
        <AimMark size={34} />
        <AimWordmark className="text-[21px]" />
        <NotificationsBell className="ml-auto hidden lg:block" />
      </div>
      <button
        type="button"
        onClick={() => {
          navigate(newPlanPath());
          onNavigate?.();
        }}
        className="mb-2.5 flex min-h-11 items-center justify-center gap-2 rounded-xl bg-accent px-3 text-sm font-semibold text-white"
      >
        <span aria-hidden="true">+</span> New plan
      </button>
      <nav aria-label="Main" className="flex flex-col gap-0.5">
        {MAIN_PAGES.map((page) => (
          <NavLink
            key={page.to}
            to={page.to}
            end={page.to === "/"}
            className={side}
            onClick={onNavigate}
            onMouseEnter={() => prefetch(page.to)}
            onFocus={() => prefetch(page.to)}
            aria-label={page.title}
          >
            {({ isActive }) => (
              <>
                <span className="block text-sm font-semibold">{page.title}</span>
                <span aria-hidden="true" className={`mt-px block text-xs ${isActive ? "text-[#4338CA]" : "text-muted"}`}>
                  {page.hint}
                </span>
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <p className="px-3 pt-3.5 pb-1 text-[11px] font-semibold tracking-[.04em] text-muted">MORE</p>
      <nav aria-label="More" className="flex flex-col gap-0.5">
        <NavLink
          to={LIBRARY.to}
          className={side}
          onClick={onNavigate}
          onMouseEnter={() => prefetch(LIBRARY.to)}
          onFocus={() => prefetch(LIBRARY.to)}
          aria-label={LIBRARY.title}
        >
          <span className="text-sm">{LIBRARY.title}</span>{" "}
          <span aria-hidden="true" className="text-xs text-muted">
            · your files
          </span>
        </NavLink>
        {me.data?.teams_enabled && (
          <NavLink to="/teams" className={side} onClick={onNavigate}>
            <span className="text-sm">Teams</span>
          </NavLink>
        )}
      </nav>

      <div className="mt-auto rounded-[14px] border border-border p-3">
        <div className="flex items-center gap-2.5">
          <span className="flex h-[34px] w-[34px] flex-none items-center justify-center rounded-full bg-[#E0E7FF] font-semibold text-accent-ink">
            {name.slice(0, 1).toUpperCase()}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[13px] font-semibold text-ink">{name}</span>
            <span className="block text-[11px] text-muted">You, settings, memory</span>
          </span>
        </div>
        <nav aria-label="Profile" className="mt-2.5 flex flex-col text-[13px]">
          <NavLink to={YOU.to} onClick={onNavigate} className="flex min-h-11 items-center rounded-lg px-1 text-ink-soft no-underline hover:bg-routine">
            {YOU.title}
          </NavLink>
          {staff && (
            <NavLink
              to={OPERATIONS.to}
              onClick={onNavigate}
              className="flex min-h-11 items-center gap-2 rounded-lg px-1 text-ink-soft no-underline hover:bg-routine"
            >
              {OPERATIONS.title}
              {badge && <span className="rounded-full bg-accent-soft px-1.5 py-px text-[11px] text-accent-ink">{badge}</span>}
            </NavLink>
          )}
          {canSignOut && (
            <button type="button" onClick={signOut} className="flex min-h-11 items-center rounded-lg px-1 text-left text-ink-soft hover:bg-routine">
              Sign out
            </button>
          )}
        </nav>
      </div>
    </div>
  );
}

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const prefetch = usePrefetch();

  useEffect(() => setOpen(false), [location.pathname, location.search]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <div className="flex min-h-dvh flex-col lg:flex-row">
      <aside className="aim-no-print sticky top-0 hidden h-dvh w-[264px] flex-none overflow-y-auto border-r border-border bg-surface lg:block">
        <Sidebar />
      </aside>

      <header className="aim-no-print sticky top-0 z-30 flex items-center gap-2 border-b border-border bg-surface px-2 py-1.5 lg:hidden">
        <button
          type="button"
          aria-label="Open menu"
          aria-expanded={open}
          onClick={() => setOpen(true)}
          className="flex h-11 w-11 items-center justify-center rounded-xl text-ink-soft"
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <Link to="/" className="flex min-h-11 items-center gap-2 no-underline" aria-label="AIm, Today">
          <AimMark size={26} />
          <AimWordmark className="text-lg" />
        </Link>
        <NotificationsBell className="ml-auto" />
      </header>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" aria-label="Close menu" className="absolute inset-0 bg-ink/40" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-[min(300px,85vw)] overflow-y-auto bg-surface shadow-xl">
            <Sidebar onNavigate={() => setOpen(false)} />
          </div>
        </div>
      )}

      <main className="mx-auto w-full min-w-0 max-w-[1440px] flex-1 px-4 pb-28 pt-4 lg:px-9 lg:pb-10 lg:pt-7">
        <Outlet />
      </main>

      <nav aria-label="Tabs" className="aim-no-print fixed inset-x-0 bottom-0 z-30 flex gap-1 border-t border-border bg-surface p-2 lg:hidden">
        {MAIN_PAGES.map((page) => (
          <NavLink key={page.to} to={page.to} end={page.to === "/"} className={tab} onTouchStart={() => prefetch(page.to)}>
            {page.title}
          </NavLink>
        ))}
        <button type="button" aria-expanded={open} onClick={() => setOpen(true)} className={tab({ isActive: false })}>
          More
        </button>
      </nav>
    </div>
  );
}
