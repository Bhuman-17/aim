// AppLayout.tsx — The frame around every page: side navigation on desktop, bottom tabs on phones.
// Mobile first: bottom tabs below 1024 px, side navigation on laptops (docs/DESIGN.md → Phone and laptop).
import { NavLink, Outlet } from "react-router-dom";
import { AimMark, AimWordmark } from "../brand/AimLogo";

const tabs = [
  { to: "/chat", label: "Chat" },
  { to: "/calendar", label: "Calendar" },
  { to: "/goals", label: "Goals" },
  { to: "/dashboard", label: "Progress" },
  { to: "/settings", label: "Settings" },
];

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 text-sm ${isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-200"}`;

export function AppLayout() {
  return (
    <div className="flex min-h-dvh flex-col lg:flex-row">
      <nav className="hidden w-56 flex-col gap-1 border-r border-slate-200 bg-white p-4 lg:flex">
        <span className="mb-4 flex items-center gap-2">
          <AimMark size={28} />
          <AimWordmark className="text-xl" />
        </span>
        {tabs.map((tab) => (
          <NavLink key={tab.to} to={tab.to} className={linkClass}>
            {tab.label}
          </NavLink>
        ))}
      </nav>

      <main className="flex-1 mx-auto w-full max-w-[1200px] p-4 pb-24 lg:p-8 lg:pb-8">
        <Outlet />
      </main>

      <nav className="fixed inset-x-0 bottom-0 flex justify-around border-t border-slate-200 bg-white p-2 lg:hidden">
        {tabs.map((tab) => (
          <NavLink key={tab.to} to={tab.to} className={linkClass}>
            {tab.label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
