// App.tsx — Page routing (AIm v2). Every page sits inside the layout and its own ErrorBoundary,
// behind the consent screen (ConsentGate) until the user has accepted it, and names itself in the
// browser tab (PageTitle).
// Sections: Today (/), Plans (/plans, a plan at /plans/:goalId, a new plan's conversation at
// /plans/new), Calendar, Insights, Library, You (/you) and Operations. Old URLs (/goals, /chat,
// /chats, /dashboard, /notes, /settings) redirect, keeping their query string. Teams are hidden unless
// the server says teams_enabled; their URLs then lead to Today.
// The heavy pages load on first visit (React.lazy via pages/lazyPages.ts, also used for hover
// prefetch): Insights and the plan page pull in Recharts, Calendar pulls in FullCalendar. A chunk that
// fails to load (a stale tab after a deploy) reloads the app once (utils/lazyWithReload.ts).
// WakeBanner sits above everything while the API host starts after a quiet spell (api/wake.ts).
import { Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation, useParams } from "react-router";
import { ConsentGate } from "./components/common/ConsentGate";
import { ErrorBoundary } from "./components/common/ErrorBoundary";
import { PageSkeleton } from "./components/common/Skeleton";
import { PageTitle } from "./components/common/PageTitle";
import { WakeBanner } from "./components/common/WakeBanner";
import { AppLayout } from "./components/layout/AppLayout";
import { useMe } from "./hooks/usePilotData";
import { ChatPage } from "./pages/ChatPage";
import { GoalsPage } from "./pages/GoalsPage";
import { HomePage } from "./pages/HomePage";
import { JoinTeamPage } from "./pages/JoinTeamPage";
import { loadCalendar, loadInsights, loadOperations, loadPlan, loadTeam } from "./pages/lazyPages";
import { NotesPage } from "./pages/NotesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TeamsPage } from "./pages/TeamsPage";
import { lazyWithReload } from "./utils/lazyWithReload";

const CalendarPage = lazyWithReload(() => loadCalendar().then((m) => ({ default: m.CalendarPage })));
const DashboardPage = lazyWithReload(() => loadInsights().then((m) => ({ default: m.DashboardPage })));
const GoalDetailPage = lazyWithReload(() => loadPlan().then((m) => ({ default: m.GoalDetailPage })));
const OperationsPage = lazyWithReload(() => loadOperations().then((m) => ({ default: m.OperationsPage })));
const TeamPage = lazyWithReload(() => loadTeam().then((m) => ({ default: m.TeamPage })));

/** Teams are hidden in v2 (TEAMS_ENABLED); with the flag off their URLs lead to Today. */
function TeamsOnly({ children }: { children: ReactNode }) {
  const me = useMe();
  if (me.isPending) return <PageSkeleton />;
  return me.data?.teams_enabled ? <>{children}</> : <Navigate to="/" replace />;
}

/** An old URL → its v2 home, keeping the query string (e.g. /chat?thread=… → /plans/new?thread=…). */
function Moved({ to }: { to: string }) {
  const { search, state } = useLocation();
  return <Navigate to={`${to}${search}`} replace state={state} />;
}

function MovedPlan() {
  const { goalId = "" } = useParams();
  return <Moved to={`/plans/${encodeURIComponent(goalId)}`} />;
}

const pages = [
  { path: "/", title: null, element: <HomePage /> },
  { path: "/plans", title: "Plans", element: <GoalsPage /> },
  { path: "/plans/new", title: "New plan", element: <ChatPage /> },
  { path: "/plans/:goalId", title: "Plan", element: <GoalDetailPage /> },
  { path: "/calendar", title: "Calendar", element: <CalendarPage /> },
  { path: "/insights", title: "Insights", element: <DashboardPage /> },
  { path: "/library", title: "Library", element: <NotesPage /> },
  { path: "/you", title: "You and settings", element: <SettingsPage /> },
  { path: "/operations", title: "Operations", element: <OperationsPage /> },
  { path: "/teams", title: "Teams", element: <TeamsOnly><TeamsPage /></TeamsOnly> },
  { path: "/teams/:teamId", title: "Team", element: <TeamsOnly><TeamPage /></TeamsOnly> },
  { path: "/join/:token", title: "Join a team", element: <TeamsOnly><JoinTeamPage /></TeamsOnly> },
];

const moved = [
  { path: "/goals", to: "/plans" },
  { path: "/chat", to: "/plans/new" },
  { path: "/chats", to: "/plans" },
  { path: "/dashboard", to: "/insights" },
  { path: "/notes", to: "/library" },
  { path: "/settings", to: "/you" },
];

export default function App() {
  return (
    <>
      <WakeBanner />
      <ConsentGate>
        <Routes>
          <Route element={<AppLayout />}>
            {pages.map(({ path, title, element }) => (
              <Route
                key={path}
                path={path}
                element={
                  <ErrorBoundary>
                    <PageTitle title={title} />
                    <Suspense fallback={<PageSkeleton />}>{element}</Suspense>
                  </ErrorBoundary>
                }
              />
            ))}
            {moved.map(({ path, to }) => (
              <Route key={path} path={path} element={<Moved to={to} />} />
            ))}
            <Route path="/goals/:goalId" element={<MovedPlan />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </ConsentGate>
    </>
  );
}
