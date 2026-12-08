// AppLayout.tsx — The frame around every page: side navigation on desktop, bottom tabs on phones.
// Mobile first: bottom tabs below 1024 px, side navigation on laptops (docs/DESIGN.md → Phone and laptop).
// Teams is in the side navigation only; on phones it is reached from the Goals page (five tabs fit).
import { NavLink, Outlet } from "react-router-dom";
import { AimMark, AimWordmark } from "../brand/AimLogo";
import { NotificationsBell } from "../notifications/NotificationsBell";

const tabs = [
  { to: "/chat", label: "Chat" },
  { to: "/calendar", label: "Calendar" },
  { to: "/goals", label: "Goals" },
  { to: "/dashboard", label: "Progress" },
  { to: "/settings", label: "You" },
];

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 items-center justify-center rounded-xl px-3 text-sm ${
    isActive ? "bg-accent text-white" : "text-muted hover:bg-accent-soft"
  }`;

export function AppLayout() {
  return (
    <div className="flex min-h-dvh flex-col lg:flex-row">
      <nav className="hidden w-56 flex-col gap-1 border-r border-border bg-surface p-4 lg:flex">
        <span className="mb-4 flex items-center gap-2">
          <AimMark size={28} />
          <AimWordmark className="text-xl" />
          <NotificationsBell className="ml-auto" />
        </span>
        {[...tabs.slice(0, 4), { to: "/teams", label: "Teams" }, tabs[4]].map((tab) => (
          <NavLink key={tab.to} to={tab.to} className={linkClass}>
            {tab.label}
          </NavLink>
        ))}
      </nav>

      <header className="flex items-center gap-2 border-b border-border bg-surface px-4 py-2 lg:hidden">
        <AimMark size={24} />
        <AimWordmark className="text-lg" />
        <NotificationsBell className="ml-auto" />
      </header>

      <main className="flex-1 mx-auto w-full max-w-[1200px] p-4 pb-24 lg:p-8 lg:pb-8">
        <Outlet />
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-30 flex justify-around border-t border-border bg-surface p-2 lg:hidden">
        {tabs.map((tab) => (
          <NavLink key={tab.to} to={tab.to} className={linkClass}>
            {tab.label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
