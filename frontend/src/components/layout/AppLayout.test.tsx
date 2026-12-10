// AppLayout.test.tsx — The shell: main links, Operations only for admins/reviewers, recent chats
// and the role badge on the user card.
import { screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { meApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Me } from "../../types/api";
import { rememberChat } from "../../utils/recentChats";
import { AppLayout } from "./AppLayout";

const me = (extra: Partial<Me>): Me => ({
  id: "u1",
  display_name: "Asha",
  email: null,
  timezone: "Asia/Kolkata",
  terms_accepted_at: "2026-12-01T00:00:00Z",
  spaces: [],
  preferences: {
    day_start: "06:30",
    day_end: "23:00",
    work_weekdays: [0, 1, 2, 3, 4, 5, 6],
    focus_level: "medium",
    max_sessions_per_day: 2,
    approval_mode: "ask",
    autonomy: "copilot",
    reminders_on: true,
    reminder_minutes: 15,
    deadline_days: 3,
    at_risk_alerts: true,
    quiet_start: null,
    quiet_end: null,
    briefing_email: false,
    briefing_hour: 7,
  },
  ...extra,
});

beforeEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
  vi.spyOn(meApi, "notifications").mockResolvedValue({ unread: 0, items: [] });
});

test("a user sees the main pages and recent chats, but no Operations", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ roles: [] }));
  rememberChat("u1:t1", "Plan my sister's wedding");
  renderWithProviders(<AppLayout />);

  const nav = within(screen.getByRole("navigation", { name: "Main" }));
  for (const name of ["Home", "Chat", "Goals", "Calendar", "Progress", "Teams", "Notes"]) {
    expect(nav.getByRole("link", { name })).toBeInTheDocument();
  }
  expect(await screen.findByText("user-aim")).toBeInTheDocument();
  expect(nav.queryByRole("link", { name: "Operations" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Plan my sister's wedding" })).toHaveAttribute("href", "/chat?thread=u1%3At1");
});

test("an admin sees Operations and the admin badge", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ roles: ["admin-aim"], is_admin: true }));
  renderWithProviders(<AppLayout />);
  expect(await screen.findByRole("link", { name: "Operations" })).toHaveAttribute("href", "/operations");
  expect(screen.getByText("admin-aim")).toBeInTheDocument();
});
