// App.tsx — Page routing. Every page sits inside the layout and its own ErrorBoundary,
// behind the consent screen (ConsentGate) until the user has accepted it, and names itself in the
// browser tab (PageTitle).
// The heavy pages load on first visit (React.lazy): Progress and Team pull in Recharts, Calendar pulls
// in FullCalendar. The first screens (Home, Chat) stay in the main bundle. A chunk that fails to load (a stale
// tab after a deploy) reloads the app once (utils/lazyWithReload.ts); a second failure is caught by
// the page's ErrorBoundary like any other error. WakeBanner sits above everything: it shows
// "Waking up the server…" while the API host starts after a quiet spell (api/wake.ts).
import { Suspense } from "react";
import { Route, Routes } from "react-router";
import { ConsentGate } from "./components/common/ConsentGate";
import { ErrorBoundary } from "./components/common/ErrorBoundary";
import { PageTitle } from "./components/common/PageTitle";
import { WakeBanner } from "./components/common/WakeBanner";
import { AppLayout } from "./components/layout/AppLayout";
import { ChatPage } from "./pages/ChatPage";
import { ChatsPage } from "./pages/ChatsPage";
import { GoalsPage } from "./pages/GoalsPage";
import { HomePage } from "./pages/HomePage";
import { JoinTeamPage } from "./pages/JoinTeamPage";
import { NotesPage } from "./pages/NotesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TeamsPage } from "./pages/TeamsPage";
import { lazyWithReload } from "./utils/lazyWithReload";

const CalendarPage = lazyWithReload(() =>
  import("./pages/CalendarPage").then((m) => ({ default: m.CalendarPage })),
);
const DashboardPage = lazyWithReload(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
const GoalDetailPage = lazyWithReload(() =>
  import("./pages/GoalDetailPage").then((m) => ({ default: m.GoalDetailPage })),
);
const OperationsPage = lazyWithReload(() =>
  import("./pages/OperationsPage").then((m) => ({ default: m.OperationsPage })),
);
const TeamPage = lazyWithReload(() =>
  import("./pages/TeamPage").then((m) => ({ default: m.TeamPage })),
);

const pages = [
  { path: "/", title: null, element: <HomePage /> },
  { path: "/chat", title: "Chat", element: <ChatPage /> },
  { path: "/chats", title: "Chats", element: <ChatsPage /> },
  { path: "/notes", title: "Notes", element: <NotesPage /> },
  { path: "/calendar", title: "Calendar", element: <CalendarPage /> },
  { path: "/goals", title: "Goals", element: <GoalsPage /> },
  { path: "/goals/:goalId", title: "Goal", element: <GoalDetailPage /> },
  { path: "/dashboard", title: "Progress", element: <DashboardPage /> },
  { path: "/settings", title: "You", element: <SettingsPage /> },
  { path: "/teams", title: "Teams", element: <TeamsPage /> },
  { path: "/teams/:teamId", title: "Team", element: <TeamPage /> },
  { path: "/join/:token", title: "Join a team", element: <JoinTeamPage /> },
  { path: "/operations", title: "Operations", element: <OperationsPage /> },
];

const loading = (
  <p role="status" className="text-muted">
    Loading…
  </p>
);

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
                    <Suspense fallback={loading}>{element}</Suspense>
                  </ErrorBoundary>
                }
              />
            ))}
          </Route>
        </Routes>
      </ConsentGate>
    </>
  );
}
