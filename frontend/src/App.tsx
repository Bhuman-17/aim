// App.tsx — Page routing. Every page sits inside the layout and its own ErrorBoundary,
// behind the consent screen (ConsentGate) until the user has accepted it.
import { Navigate, Route, Routes } from "react-router-dom";
import { ConsentGate } from "./components/common/ConsentGate";
import { ErrorBoundary } from "./components/common/ErrorBoundary";
import { AppLayout } from "./components/layout/AppLayout";
import { CalendarPage } from "./pages/CalendarPage";
import { ChatPage } from "./pages/ChatPage";
import { DashboardPage } from "./pages/DashboardPage";
import { GoalsPage } from "./pages/GoalsPage";
import { JoinTeamPage } from "./pages/JoinTeamPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TeamPage } from "./pages/TeamPage";
import { TeamsPage } from "./pages/TeamsPage";

const pages = [
  { path: "/chat", element: <ChatPage /> },
  { path: "/calendar", element: <CalendarPage /> },
  { path: "/goals", element: <GoalsPage /> },
  { path: "/dashboard", element: <DashboardPage /> },
  { path: "/settings", element: <SettingsPage /> },
  { path: "/teams", element: <TeamsPage /> },
  { path: "/teams/:teamId", element: <TeamPage /> },
  { path: "/join/:token", element: <JoinTeamPage /> },
];

export default function App() {
  return (
    <ConsentGate>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<Navigate to="/chat" replace />} />
          {pages.map(({ path, element }) => (
            <Route key={path} path={path} element={<ErrorBoundary>{element}</ErrorBoundary>} />
          ))}
        </Route>
      </Routes>
    </ConsentGate>
  );
}
