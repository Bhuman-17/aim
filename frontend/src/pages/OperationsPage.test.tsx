// OperationsPage.test.tsx — Tabs by role: admins see Admin + SLOs (+ Reviewer), reviewers only
// Reviewer, everyone else a short note. Status is an icon and a word.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { adminApi, meApi } from "../api/pilotApi";
import { renderWithProviders } from "../test/renderWithProviders";
import type { Me, ReviewItem, SloReport } from "../types/api";
import { OperationsPage } from "./OperationsPage";

const me = (extra: Partial<Me>): Me => ({
  id: "u1",
  display_name: "Ops",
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

const REPORT: SloReport = {
  run: "baseline",
  finished: "2026-12-08T16:57:40+00:00",
  commit: "1d788bc",
  models: { aim: "gpt-5-mini", judge: "gpt-5-nano" },
  cost: { spent_usd: 0.4735, cap_usd: 3, calls: 689, tokens: { "gpt-5-mini": { input: 531276, cached: 72704, output: 161580, calls: 515 } } },
  slo: {
    unauthorized_access: { label: "Unauthorized access", group: "Safety and privacy", kind: "zero", target: 0, measured: 4, value: 0, display: "0", status: "PASS", failing: [] },
    plan_latency: { label: "Plan latency", group: "Speed", kind: "seconds", target: 30, measured: 10, value: 46.2, display: "46.2 s", status: "FAIL", failing: ["G003"] },
  },
  counts: { PASS: 1, LIMITED: 0, FAIL: 1, BLOCKED: 0 },
  judge_agreement: 1,
};

beforeEach(() => vi.restoreAllMocks());

test("an admin sees the run's cost and the SLOs against their targets", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ is_admin: true, roles: ["admin-aim"] }));
  vi.spyOn(adminApi, "sloReport").mockResolvedValue(REPORT);
  renderWithProviders(<OperationsPage />);

  expect(await screen.findByText("$0.47")).toBeInTheDocument();
  expect(screen.getByText("1 of 2")).toBeInTheDocument();
  expect(screen.getByRole("tab", { name: "Reviewer" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "SLOs" }));
  expect(await screen.findByText("target ≤ 30 s")).toBeInTheDocument();
  expect(screen.getByText("46.2 s")).toBeInTheDocument();
  expect(screen.getByText("FAIL")).toBeInTheDocument();
  expect(screen.getByText("Failing: G003")).toBeInTheDocument();
});

test("a reviewer sees the queue and can resolve or escalate", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ is_reviewer: true, roles: ["reviewer-aim"] }));
  const report = vi.spyOn(adminApi, "sloReport");
  const item = (over: Partial<ReviewItem>): ReviewItem => ({
    id: "i1",
    source: "eval",
    category: "G001: detail_pickup",
    summary: "detail_pickup: asked 5 questions (max 3)",
    user_note: "",
    status: "open",
    note: "",
    created_at: "2026-12-10T05:00:00Z",
    updated_at: "2026-12-10T05:00:00Z",
    ...over,
  });
  vi.spyOn(adminApi, "reviewQueue").mockResolvedValue({
    run: "dayrun",
    counts: { open: 2, escalated: 1, resolved: 1 },
    items: [
      item({ id: "e1", status: "escalated", source: "feedback", category: "plan", summary: "Trip plan", user_note: "Too many steps" }),
      item({}),
      item({ id: "s1", source: "safety", category: "refuse: exam_cheating", summary: "" }),
      item({ id: "r1", status: "resolved", category: "G002: routing", note: "fixed" }),
    ],
  });
  const act = vi.spyOn(adminApi, "act").mockResolvedValue(item({ status: "resolved" }));
  renderWithProviders(<OperationsPage />);

  expect(await screen.findByText("G001: detail_pickup")).toBeInTheDocument();
  expect(screen.getByText("detail_pickup: asked 5 questions (max 3)")).toBeInTheDocument();
  expect(screen.getByText("User's note: Too many steps")).toBeInTheDocument();
  expect(screen.getByText("No text is kept for refusals, only the category.")).toBeInTheDocument();
  expect(screen.queryByText("G002: routing")).not.toBeInTheDocument(); // resolved items are under "Resolved"
  expect(screen.getByRole("button", { name: "To do (3)" })).toHaveAttribute("aria-pressed", "true");

  const escalated = screen.getByRole("listitem", { name: "👎 from a user: plan" });
  expect(within(escalated).getByText("Escalated")).toBeInTheDocument();
  expect(within(escalated).queryByRole("button", { name: "Escalate" })).not.toBeInTheDocument();

  const evalRow = screen.getByRole("listitem", { name: "Eval item: G001: detail_pickup" });
  fireEvent.change(within(evalRow).getByRole("textbox"), { target: { value: "prompt fixed" } });
  fireEvent.click(within(evalRow).getByRole("button", { name: "Resolve" }));
  await waitFor(() => expect(act).toHaveBeenCalledWith("i1", "resolve", "prompt fixed"));
  fireEvent.click(within(screen.getByRole("listitem", { name: "Safety refusal: refuse: exam_cheating" })).getByRole("button", { name: "Escalate" }));
  await waitFor(() => expect(act).toHaveBeenCalledWith("s1", "escalate", ""));

  fireEvent.click(screen.getByRole("button", { name: "Resolved (1)" }));
  expect(screen.getByText("G002: routing")).toBeInTheDocument();
  expect(screen.getByText("Reviewer: fixed")).toBeInTheDocument();
  expect(screen.queryByRole("tab", { name: "SLOs" })).not.toBeInTheDocument();
  expect(report).not.toHaveBeenCalled();
});

test("anyone else gets a short note and no data calls", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ roles: [] }));
  const report = vi.spyOn(adminApi, "sloReport");
  renderWithProviders(<OperationsPage />);
  expect(await screen.findByText(/This page is for the AIm team/)).toBeInTheDocument();
  expect(report).not.toHaveBeenCalled();
});

test("before the first run every admin tab shows a friendly empty state, not an error", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ is_admin: true, roles: ["admin-aim"] }));
  vi.spyOn(adminApi, "sloReport").mockResolvedValue(null);
  vi.spyOn(adminApi, "reviewQueue").mockResolvedValue({ run: null, counts: { open: 0, escalated: 0, resolved: 0 }, items: [] });
  renderWithProviders(<OperationsPage />);
  expect(await screen.findByText("No evaluation run yet")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "SLOs" }));
  expect(await screen.findByText("No evaluation run yet")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Reviewer" }));
  expect(await screen.findByText(/Nothing to review/)).toBeInTheDocument();
  expect(screen.queryByText(/couldn't load/i)).not.toBeInTheDocument();
});

test("a report row without a failing list (the production crash, 11 Dec) still renders", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ is_admin: true, roles: ["admin-aim"] }));
  const old = { ...REPORT.slo.plan_latency } as Partial<SloReport["slo"][string]>;
  delete old.failing;
  vi.spyOn(adminApi, "sloReport").mockResolvedValue({ ...REPORT, slo: { plan_latency: old as SloReport["slo"][string] } });
  renderWithProviders(<OperationsPage />);
  fireEvent.click(await screen.findByRole("tab", { name: "SLOs" }));
  expect(await screen.findByText("46.2 s")).toBeInTheDocument();
  expect(screen.queryByText(/couldn't load/i)).not.toBeInTheDocument();
});

test("a server problem says so kindly and offers Try again", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me({ is_admin: true, roles: ["admin-aim"] }));
  const report = vi.spyOn(adminApi, "sloReport").mockRejectedValueOnce(new Error("boom")).mockResolvedValue(REPORT);
  renderWithProviders(<OperationsPage />);
  expect(await screen.findByText(/couldn't reach the server/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("$0.47")).toBeInTheDocument();
  expect(report).toHaveBeenCalledTimes(2);
});
