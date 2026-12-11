// ConsentGate.test.tsx — The app stays hidden until the consent screen is accepted.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { meApi } from "../../api/pilotApi";
import { CONSENT_BUTTON, CONSENT_TITLE } from "../../content/disclaimers";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Me } from "../../types/api";
import { ConsentGate } from "./ConsentGate";

const me = (accepted: string | null): Me => ({
  id: "u1",
  display_name: "Test",
  email: null,
  timezone: "Asia/Kolkata",
  terms_accepted_at: accepted,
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
});

beforeEach(() => {
  vi.restoreAllMocks();
  localStorage.setItem("aim.welcomed.u1", "x"); // the first-run welcome has its own tests (onboarding/Welcome.test.tsx)
});

test("blocks the app until the user accepts", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me(null));
  const accept = vi.spyOn(meApi, "acceptTerms").mockResolvedValue(me("2026-12-03T20:00:00Z"));
  renderWithProviders(<ConsentGate>secret app</ConsentGate>);

  expect(await screen.findByText(CONSENT_TITLE)).toBeInTheDocument();
  expect(screen.queryByText("secret app")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: CONSENT_BUTTON }));
  await waitFor(() => expect(screen.getByText("secret app")).toBeInTheDocument());
  expect(accept).toHaveBeenCalledOnce();
});

test("shows the app straight away once accepted", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me("2026-12-01T10:00:00Z"));
  renderWithProviders(<ConsentGate>the app</ConsentGate>);
  expect(await screen.findByText("the app")).toBeInTheDocument();
});

test("asks once what to call the user when the sign-in gave no name, and refuses an email", async () => {
  localStorage.removeItem("aim.name-skipped.u1");
  const noName = { ...me("2026-12-03T20:00:00Z"), display_name: null, needs_name: true };
  vi.spyOn(meApi, "get").mockResolvedValue(noName);
  const update = vi.spyOn(meApi, "updateProfile").mockResolvedValue({ ...noName, display_name: "Asha", needs_name: false });
  renderWithProviders(<ConsentGate>secret app</ConsentGate>);

  const box = await screen.findByLabelText("What should AIm call you?");
  expect(screen.queryByText("secret app")).not.toBeInTheDocument();
  fireEvent.change(box, { target: { value: "asha+aim@example.com" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("not an email address");
  expect(update).not.toHaveBeenCalled();

  fireEvent.change(box, { target: { value: " Asha " } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await waitFor(() => expect(screen.getByText("secret app")).toBeInTheDocument());
  expect(update).toHaveBeenCalledWith("Asha");
});

test("Not now skips the name question on this device", async () => {
  localStorage.removeItem("aim.name-skipped.u1");
  vi.spyOn(meApi, "get").mockResolvedValue({ ...me("2026-12-03T20:00:00Z"), display_name: null, needs_name: true });
  renderWithProviders(<ConsentGate>secret app</ConsentGate>);
  fireEvent.click(await screen.findByRole("button", { name: "Not now" }));
  expect(await screen.findByText("secret app")).toBeInTheDocument();
  expect(localStorage.getItem("aim.name-skipped.u1")).toBe("1");
});
