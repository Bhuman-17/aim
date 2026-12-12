// PlanTabs.test.tsx — The plan page's Conversation (history + message carries on in that chat), Files
// (only this plan's PDFs; a new one is linked to the plan) and Changes (newest first, with Undo).
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { chatApi } from "../../api/chatApi";
import { documentsApi } from "../../api/documentsApi";
import { goalsApi, planChangesApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Goal, NoteDocument, PlanChange } from "../../types/api";
import { PlanChanges, PlanConversation, PlanFiles } from "./PlanTabs";

const navigate = vi.fn();
vi.mock("react-router", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router")>()),
  useNavigate: () => navigate,
}));

const GOAL: Goal = {
  id: "g1", space_id: "s1", goal_type: null, domain: "trip", plan_shape: "itinerary", title: "Dubai trip",
  deadline: "2026-12-31T18:30:00Z", priority: "medium", importance: "normal", priority_score: null, status: "planned",
  created_at: "2026-12-11T15:12:00Z",
};
const doc = (id: string, goal_id: string | null): NoteDocument => ({
  id, title: `${id}.pdf`, filename: `${id}.pdf`, page_count: 2, size_bytes: 1000, goal_id, chunk_count: 3,
  created_at: "2026-12-11T10:00:00Z", has_file: true,
});

beforeEach(() => {
  vi.restoreAllMocks();
  navigate.mockReset();
});

test("Conversation shows the plan's chat and a message carries on in it", async () => {
  vi.spyOn(chatApi, "list").mockResolvedValue([
    { thread_id: "u1:t9", title: "Dubai", title_source: "auto", goal_id: "g1", created_at: GOAL.created_at, updated_at: GOAL.created_at },
  ]);
  vi.spyOn(chatApi, "history").mockResolvedValue({
    thread_id: "u1:t9", lines: [{ role: "user", text: "Plan Dubai 25–31 Dec" }, { role: "assistant", text: "Here's your plan." }],
    questions: null, round: 1, plan: null, goal_id: "g1",
  });
  renderWithProviders(<PlanConversation goal={GOAL} />);
  expect(await screen.findByText("Plan Dubai 25–31 Dec")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Message about this plan"), { target: { value: "Add a beach day" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(navigate).toHaveBeenCalledWith("/plans/new?thread=u1%3At9", { state: { message: "Add a beach day" } });
});

test("Files lists only this plan's PDFs; a new one is linked to the plan", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([doc("ticket", "g1"), doc("other", "g2")]);
  const upload = vi.spyOn(documentsApi, "upload").mockResolvedValue(doc("visa", "g1"));
  renderWithProviders(<PlanFiles goalId="g1" />);
  expect(await screen.findByText("ticket.pdf")).toBeInTheDocument();
  expect(screen.queryByText("other.pdf")).not.toBeInTheDocument();
  const file = new File(["%PDF"], "visa.pdf", { type: "application/pdf" });
  fireEvent.change(screen.getByLabelText("Add a PDF to this plan"), { target: { files: [file] } });
  await waitFor(() => expect(upload).toHaveBeenCalledWith(file, "g1"));
});

test("a file that isn't about the plan is kept in the Library, and can be used for the plan anyway", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([]);
  vi.spyOn(documentsApi, "upload").mockResolvedValue({
    ...doc("payslip", null),
    relevance: { relevant: false, about: "a salary slip from March", goal_id: "g1", goal_title: "Dubai trip" },
  });
  const attach = vi.spyOn(documentsApi, "attach").mockResolvedValue(doc("payslip", "g1"));
  renderWithProviders(<PlanFiles goalId="g1" />);
  const file = new File(["%PDF"], "payslip.pdf", { type: "application/pdf" });
  fireEvent.change(await screen.findByLabelText("Add a PDF to this plan"), { target: { files: [file] } });
  const notice = await screen.findByRole("status", { name: "Kept in your Library" });
  expect(notice).toHaveTextContent("This looks like a salary slip from March, not your “Dubai trip” plan, so I kept it in your Library.");
  expect(within(notice).getByRole("link", { name: "Open the Library" })).toHaveAttribute("href", "/library");
  fireEvent.click(within(notice).getByRole("button", { name: "Use it for this plan anyway" }));
  await waitFor(() => expect(attach).toHaveBeenCalledWith("payslip", "g1"));
  await waitFor(() => expect(screen.queryByRole("status", { name: "Kept in your Library" })).not.toBeInTheDocument());
});

test("Changes lists edits and re-plans newest first, with Undo for applied ones", async () => {
  vi.spyOn(goalsApi, "revisions").mockResolvedValue([
    { id: "r1", goal_id: "g1", source: "page", status: "applied", summary: ["Hotel changed to luxury"], fits: true,
      needed_minutes: 0, available_minutes: 0, leftover_minutes: 0, sessions: [], created_at: "2026-12-11T15:14:00Z", can_undo: false },
  ]);
  const change: PlanChange = { id: "c1", status: "applied", reason: "Desert safari moved to Sun 27", items: [], fits: true, leftover_minutes: 0, created_at: "2026-12-11T15:21:00Z" };
  vi.spyOn(goalsApi, "replans").mockResolvedValue([change]);
  const act = vi.spyOn(planChangesApi, "act").mockResolvedValue({ ...change, status: "undone" });
  renderWithProviders(<PlanChanges goal={GOAL} />);
  const rows = await screen.findAllByRole("listitem");
  await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(3));
  const texts = screen.getAllByRole("listitem").map((li) => li.textContent ?? "");
  expect(texts[0]).toMatch(/^Desert safari moved to Sun 27/);
  expect(texts[1]).toMatch(/^Hotel changed to luxury/);
  expect(texts[2]).toMatch(/^Plan created/);
  expect(rows.length).toBeGreaterThan(0);
  fireEvent.click(within(screen.getAllByRole("listitem")[0]).getByRole("button", { name: "Undo" }));
  await waitFor(() => expect(act).toHaveBeenCalledWith("c1", "undo"));
});
