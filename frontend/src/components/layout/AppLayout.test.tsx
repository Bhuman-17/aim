// AppLayout.test.tsx — The v2 shell: four sections with hints, More → Library, the profile menu
// (You, Operations only for admins/reviewers, Sign out), Teams only with the server flag.
import { screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { chatApi } from "../../api/chatApi";
import { meApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Me } from "../../types/api";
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
  vi.spyOn(chatApi, "list").mockResolvedValue([]);
});

test("a user sees Today, Plans, Calendar, Insights with hints, Library under More, and no Operations or Teams", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ roles: [] }));
  renderWithProviders(<AppLayout />);

  const nav = within(screen.getByRole("navigation", { name: "Main" }));
  for (const [name, href] of [["Today", "/"], ["Plans", "/plans"], ["Calendar", "/calendar"], ["Insights", "/insights"]]) {
    expect(nav.getByRole("link", { name })).toHaveAttribute("href", href);
  }
  expect(nav.getByText("Am I on track?")).toBeInTheDocument(); // the one-line hint
  expect(within(screen.getByRole("navigation", { name: "More" })).getByRole("link", { name: "Library" })).toHaveAttribute("href", "/library");
  expect(screen.queryByRole("link", { name: /Chat/ })).not.toBeInTheDocument(); // no separate Chat tab
  const profile = within(screen.getByRole("navigation", { name: "Profile" }));
  expect(profile.getByRole("link", { name: "You and settings" })).toHaveAttribute("href", "/you");
  await screen.findByText("Asha");
  expect(profile.queryByRole("link", { name: /Operations/ })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Teams" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: /New plan/ })).toBeInTheDocument();
  expect(within(screen.getByRole("navigation", { name: "Tabs" })).getByRole("button", { name: "More" })).toBeInTheDocument();
});

test("an admin sees Operations with the role badge in the profile menu", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ roles: ["admin-aim"], is_admin: true }));
  renderWithProviders(<AppLayout />);
  const ops = await screen.findByRole("link", { name: /Operations/ });
  expect(ops).toHaveAttribute("href", "/operations");
  expect(within(ops).getByText("admin-aim")).toBeInTheDocument();
});

test("Teams shows only when the server switches it on", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ teams_enabled: true }));
  renderWithProviders(<AppLayout />);
  expect(await screen.findByRole("link", { name: "Teams" })).toHaveAttribute("href", "/teams");
});
