// AppLayout.tsx — The frame around every page (docs/design/Main.dc.html): a sidebar with "New goal
// or chat", the main pages, Operations for admins/reviewers, recent chats and the user card (role
// badge + Sign out). Laptops (≥1024 px): the sidebar is always there. Phones: a top bar (menu,
// logo, bell) that opens the same sidebar as a drawer, plus five bottom tabs.
// Called by: App.tsx.  Calls: hooks/usePilotData.ts (me), utils/recentChats.ts, auth/session.ts,
// components/notifications/NotificationsBell.tsx.  Tested in: components/layout/AppLayout.test.tsx.
import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { canSignOut, signOut } from "../../auth/session";
import { useMe } from "../../hooks/usePilotData";
import { onRecentChatsChange, recentChats, type RecentChat } from "../../utils/recentChats";
import { AimMark, AimWordmark } from "../brand/AimLogo";
import { NotificationsBell } from "../notifications/NotificationsBell";

const MAIN = [
  { to: "/", label: "Home", end: true },
  { to: "/chat", label: "Chat" },
  { to: "/goals", label: "Goals" },
  { to: "/calendar", label: "Calendar" },
  { to: "/dashboard", label: "Progress" },
  { to: "/teams", label: "Teams" },
  { to: "/notes", label: "Notes" },
];

const TABS = [
  { to: "/", label: "Home", end: true },
  { to: "/chat", label: "Chat" },
  { to: "/goals", label: "Goals" },
  { to: "/calendar", label: "Calendar" },
  { to: "/settings", label: "You" },
];

const side = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 items-center rounded-[10px] px-3 text-sm no-underline ${
    isActive ? "bg-accent-soft font-semibold text-accent-ink" : "text-ink-soft hover:bg-routine"
  }`;

const tab = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 flex-1 items-center justify-center rounded-xl px-2 text-sm no-underline ${
    isActive ? "bg-accent-soft font-semibold text-accent-ink" : "text-muted"
  }`;

let cachedKey = "";
let cachedList: RecentChat[] = [];
function snapshot(): RecentChat[] {
  const list = recentChats();
  const key = JSON.stringify(list);
  if (key !== cachedKey) {
    cachedKey = key;
    cachedList = list;
  }
  return cachedList;
}

function roleBadge(roles: string[] | undefined, isAdmin?: boolean, isReviewer?: boolean): string {
  if (isAdmin) return roles?.find((r) => r.startsWith("admin")) ?? "admin-aim";
  if (isReviewer) return roles?.find((r) => r.startsWith("reviewer")) ?? "reviewer-aim";
  return "user-aim";
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const me = useMe();
  const navigate = useNavigate();
  const chats = useSyncExternalStore(onRecentChatsChange, snapshot);
  const staff = me.data?.is_admin || me.data?.is_reviewer;
  const name = me.data?.display_name || "You"; // never the email (it may carry a +tag)

  return (
    <div className="flex h-full flex-col gap-1.5 px-3.5 py-5">
      <div className="flex items-center gap-2.5 px-2 pb-4">
        <AimMark size={34} />
        <AimWordmark className="text-[21px]" />
        <NotificationsBell className="ml-auto hidden lg:block" />
      </div>
      <button
        type="button"
        onClick={() => {
          navigate(`/chat?new=${Date.now()}`);
          onNavigate?.();
        }}
        className="flex min-h-11 items-center gap-2.5 rounded-[10px] border border-border-strong px-3 text-sm font-semibold"
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M12 5v14M5 12h14" />
        </svg>
        New goal or chat
      </button>
      <nav aria-label="Main" className="mt-2.5 flex flex-col gap-0.5">
        {MAIN.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className={side} onClick={onNavigate}>
            {item.label}
          </NavLink>
        ))}
        {staff && (
          <NavLink to="/operations" className={side} onClick={onNavigate}>
            Operations
          </NavLink>
        )}
      </nav>

      {chats.length > 0 && (
        <>
          <div className="mx-1 my-3 h-px bg-line" />
          <p className="px-2.5 pb-1.5 text-xs font-semibold text-muted">Recent chats</p>
          <ul className="flex flex-col">
            {chats.map((c) => (
              <li key={c.id}>
                <Link
                  to={`/chat?thread=${encodeURIComponent(c.id)}`}
                  onClick={onNavigate}
                  className="flex min-h-11 items-center truncate rounded-lg px-2.5 text-[13px] text-ink-soft no-underline hover:bg-routine"
                  title={c.title}
                >
                  <span className="truncate">{c.title}</span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}

      <div className="mt-auto flex items-center gap-2.5 rounded-xl border border-border p-3">
        <Link to="/settings" onClick={onNavigate} className="flex min-w-0 flex-1 items-center gap-2.5 no-underline" aria-label="Your settings">
          <span className="flex h-[34px] w-[34px] flex-none items-center justify-center rounded-full bg-[#E0E7FF] font-semibold text-accent-ink">
            {name.slice(0, 1).toUpperCase()}
          </span>
          <span className="min-w-0">
            <span className="block truncate text-[13px] font-semibold text-ink">{name}</span>
            <span className="rounded-full bg-accent-soft px-2 py-0.5 text-[11px] text-accent-ink">
              {roleBadge(me.data?.roles, me.data?.is_admin, me.data?.is_reviewer)}
            </span>
          </span>
        </Link>
        {canSignOut && (
          <button
            type="button"
            aria-label="Sign out"
            onClick={signOut}
            className="flex h-11 w-11 items-center justify-center rounded-lg border border-border-strong text-ink-soft"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l-5-5 5-5M5 12h12" />
            </svg>
          </button>
        )}
      </div>
    </div>
  );
}

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();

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
        <AimMark size={26} />
        <AimWordmark className="text-lg" />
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

      <main className="mx-auto w-full min-w-0 max-w-[1200px] flex-1 px-4 pb-28 pt-4 lg:px-9 lg:pb-10 lg:pt-7">
        <Outlet />
      </main>

      <nav aria-label="Tabs" className="aim-no-print fixed inset-x-0 bottom-0 z-30 flex gap-1 border-t border-border bg-surface p-2 lg:hidden">
        {TABS.map((t) => (
          <NavLink key={t.to} to={t.to} end={t.end} className={tab}>
            {t.label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
