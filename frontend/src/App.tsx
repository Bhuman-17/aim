// App.tsx — Page routing. Every page sits inside the layout and its own ErrorBoundary.
import { Navigate, Route, Routes } from "react-router-dom";
import { ErrorBoundary } from "./components/common/ErrorBoundary";
import { AppLayout } from "./components/layout/AppLayout";
import { CalendarPage } from "./pages/CalendarPage";
import { ChatPage } from "./pages/ChatPage";
import { DashboardPage } from "./pages/DashboardPage";
import { GoalsPage } from "./pages/GoalsPage";
import { SettingsPage } from "./pages/SettingsPage";

const pages = [
  { path: "/chat", element: <ChatPage /> },
  { path: "/calendar", element: <CalendarPage /> },
  { path: "/goals", element: <GoalsPage /> },
  { path: "/dashboard", element: <DashboardPage /> },
  { path: "/settings", element: <SettingsPage /> },
];

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Navigate to="/calendar" replace />} />
        {pages.map(({ path, element }) => (
          <Route key={path} path={path} element={<ErrorBoundary>{element}</ErrorBoundary>} />
        ))}
      </Route>
    </Routes>
  );
}
