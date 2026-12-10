// App.tsx — Page routing. Every page sits inside the layout and its own ErrorBoundary,
// behind the consent screen (ConsentGate) until the user has accepted it.
// The heavy pages load on first visit (React.lazy): Progress and Team pull in Recharts, Calendar pulls
// in FullCalendar. The first screens (Home, Chat) stay in the main bundle. A chunk that fails to load is
// caught by the page's ErrorBoundary like any other error. WakeBanner sits above everything: it shows
// "Waking up the server…" while the API host starts after a quiet spell (api/wake.ts).
import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { ConsentGate } from "./components/common/ConsentGate";
import { ErrorBoundary } from "./components/common/ErrorBoundary";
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

const CalendarPage = lazy(() =>
  import("./pages/CalendarPage").then((m) => ({ default: m.CalendarPage })),
);
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
const GoalDetailPage = lazy(() =>
  import("./pages/GoalDetailPage").then((m) => ({ default: m.GoalDetailPage })),
);
const OperationsPage = lazy(() =>
  import("./pages/OperationsPage").then((m) => ({ default: m.OperationsPage })),
);
const TeamPage = lazy(() =>
  import("./pages/TeamPage").then((m) => ({ default: m.TeamPage })),
);

const pages = [
  { path: "/", element: <HomePage /> },
  { path: "/chat", element: <ChatPage /> },
  { path: "/chats", element: <ChatsPage /> },
  { path: "/notes", element: <NotesPage /> },
  { path: "/calendar", element: <CalendarPage /> },
  { path: "/goals", element: <GoalsPage /> },
  { path: "/goals/:goalId", element: <GoalDetailPage /> },
  { path: "/dashboard", element: <DashboardPage /> },
  { path: "/settings", element: <SettingsPage /> },
  { path: "/teams", element: <TeamsPage /> },
  { path: "/teams/:teamId", element: <TeamPage /> },
  { path: "/join/:token", element: <JoinTeamPage /> },
  { path: "/operations", element: <OperationsPage /> },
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
            {pages.map(({ path, element }) => (
              <Route
                key={path}
                path={path}
                element={
                  <ErrorBoundary>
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
