// ChatPage.test.tsx — The chat flow with a mocked stream: questions → answers → plan → approve.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { chatApi } from "../api/chatApi";
import { documentsApi } from "../api/documentsApi";
import { CARE_NOTES, PLAN_PREVIEW_LINE } from "../content/disclaimers";
import { renderWithProviders } from "../test/renderWithProviders";
import type { ChatEvent, PlanChange, PlanPreview } from "../types/api";
import { ChatPage } from "./ChatPage";

const PLAN: PlanPreview = {
  title: "Crack GATE 2027",
  domain: "exam prep",
  plan_shape: "effort",
  summary: "Syllabus first, then practice.",
  steps: [
    {
      position: 1,
      title: "Read the syllabus",
      description: "Know what's in.",
      est_minutes: 90,
      optional: false,
      source_ref: { kind: "url", url: "https://example.org/syllabus", title: "Official syllabus" },
      latest_by: null,
    },
    { position: 2, title: "Past papers", description: "Practise.", est_minutes: 540, optional: true, source_ref: null, latest_by: null },
  ],
  sessions: [{ step_position: 1, title: "Read the syllabus", starts_at: "2026-12-04T13:30:00Z", ends_at: "2026-12-04T15:00:00Z" }],
  fits: false,
  needed_minutes: 630,
  available_minutes: 300,
  leftover_minutes: 330,
  options: ["more_time", "later_date", "drop_optional"],
  ends_on: "2027-01-31T18:30:00Z",
  care_area: "health",
  care_note: CARE_NOTES.health,
  notes: ["AIm can't make bookings or payments for you."],
  disclaimer: PLAN_PREVIEW_LINE,
  flags: ["Step 2 has no source."],
};

const emit = (events: ChatEvent[]) => async (...args: unknown[]) => {
  const onEvent = args.find((a) => typeof a === "function") as (e: ChatEvent) => void;
  events.forEach(onEvent);
};

beforeEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
  vi.spyOn(documentsApi, "list").mockResolvedValue([]);
});

test("questions, then a plan with the disclaimer above Approve and add to calendar, then booking", async () => {
  vi.spyOn(chatApi, "send").mockImplementation(
    emit([
      { event: "status", data: { step: "Checking your request" } },
      {
        event: "questions",
        data: {
          round: 1,
          questions: [
            {
              id: "level",
              text: "How much experience do you have?",
              kind: "choice",
              allow_free_text: true,
              options: [
                { label: "New to this", value: "beginner" },
                { label: "Confident", value: "advanced" },
              ],
            },
          ],
        },
      },
      { event: "done", data: { thread_id: "u1:t1", goal_id: null } },
    ]),
  );
  const resume = vi.spyOn(chatApi, "resume").mockImplementationOnce(
    emit([
      { event: "plan", data: PLAN },
      { event: "done", data: { thread_id: "u1:t1", goal_id: null } },
    ]),
  );

  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Crack GATE" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  expect(await screen.findByText("How much experience do you have?")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Answer 1 more" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "New to this" }));
  fireEvent.click(screen.getByRole("button", { name: "Build my plan" }));
  expect(resume).toHaveBeenCalledWith("u1:t1", { answers: { level: "beginner" } }, expect.any(Function));

  const cards = await screen.findAllByRole("article", { name: "Plan preview" });
  const card = within(cards[0]);
  expect(card.getByText(/Doesn't fit/)).toBeInTheDocument();
  expect(card.getByText("Drop the optional steps")).toBeInTheDocument();
  expect(card.getByRole("link", { name: /Source: Official syllabus/ })).toHaveAttribute("href", "https://example.org/syllabus");
  expect(card.getByText(CARE_NOTES.health)).toBeInTheDocument();
  expect(within(card.getByRole("region", { name: "Good to know" })).getByText(/can't make bookings/)).toBeInTheDocument();
  const line = card.getByText(PLAN_PREVIEW_LINE);
  const add = card.getByRole("button", { name: "Approve and add to calendar" });
  expect(line.compareDocumentPosition(add) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

  resume.mockImplementationOnce(
    emit([
      { event: "message", data: { text: "Done! Your plan is in your calendar." } },
      { event: "done", data: { thread_id: "u1:t1", goal_id: "g1" } },
    ]),
  );
  fireEvent.click(add);
  expect(resume).toHaveBeenLastCalledWith("u1:t1", { approve: true }, expect.any(Function));
  await waitFor(() => expect(screen.getByText(/See it in your calendar/)).toBeInTheDocument());
  expect(screen.queryByRole("article", { name: "Plan preview" })).not.toBeInTheDocument();
});

test("an error from the server is shown, not hidden", async () => {
  vi.spyOn(chatApi, "send").mockImplementation(emit([{ event: "error", data: { message: "Please read and accept how AIm works first." } }]));
  renderWithProviders(<ChatPage />);
  fireEvent.click(screen.getByRole("button", { name: "Crack GATE by February" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Please read and accept");
});

test("after a page refresh the conversation and the waiting plan are shown again", async () => {
  sessionStorage.setItem("aim.chat.thread", "u1:t1");
  const history = vi.spyOn(chatApi, "history").mockResolvedValue({
    thread_id: "u1:t1",
    lines: [
      { role: "user", text: "Crack GATE" },
      { role: "assistant", text: "Here is a plan." },
    ],
    questions: null,
    round: 0,
    plan: PLAN,
    goal_id: null,
  });
  renderWithProviders(<ChatPage />);
  expect(await screen.findByText("Crack GATE")).toBeInTheDocument();
  expect(screen.getByText("Here is a plan.")).toBeInTheDocument();
  expect(screen.getAllByText("Crack GATE 2027").length).toBeGreaterThan(0); // the plan card is back
  expect(history).toHaveBeenCalledWith("u1:t1");
});

test("a past chat reopens with its title, the answered question card with my picks and the booked plan", async () => {
  sessionStorage.setItem("aim.chat.thread", "u1:t2");
  const at = "2026-12-10T10:00:00Z";
  vi.spyOn(chatApi, "history").mockResolvedValue({
    thread_id: "u1:t2",
    lines: [{ role: "user", text: "Crack GATE" }],
    questions: null,
    round: 0,
    plan: null,
    goal_id: "g1",
    title: "Crack GATE 2027, by 1 Feb",
    items: [
      { kind: "user", payload: { text: "Crack GATE" }, at },
      {
        kind: "questions",
        payload: {
          questions: [
            { id: "level", text: "Where are you starting?", kind: "choice", allow_free_text: false, options: [{ label: "Beginner", value: "beginner" }, { label: "Revising", value: "revising" }] },
          ],
        },
        at,
      },
      { kind: "answers", payload: { answers: { level: "revising" } }, at },
      { kind: "plan", payload: PLAN as unknown as Record<string, unknown>, at },
      { kind: "booked", payload: { goal_id: "g1" }, at },
      { kind: "assistant", payload: { text: "Booked it." }, at },
    ],
  });
  renderWithProviders(<ChatPage />);
  expect(await screen.findByText("Crack GATE 2027, by 1 Feb")).toBeInTheDocument();
  const answers = screen.getByRole("region", { name: "Your answers" });
  expect(within(answers).getByText("Where are you starting?")).toBeInTheDocument();
  expect(within(answers).getByText("Revising")).toBeInTheDocument();
  expect(screen.getByText("Plan: Crack GATE 2027")).toBeInTheDocument();
  expect(screen.getByText("Booked", { selector: "span" })).toBeInTheDocument();
  expect(screen.getByText("Booked it.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Build my plan" })).not.toBeInTheDocument();
});

test("a conversation the server no longer knows is forgotten quietly", async () => {
  const { ApiError } = await import("../api/apiClient");
  sessionStorage.setItem("aim.chat.thread", "u1:gone");
  vi.spyOn(chatApi, "history").mockRejectedValue(new ApiError(404, "not_found", "Conversation not found."));
  renderWithProviders(<ChatPage />);
  await waitFor(() => expect(sessionStorage.getItem("aim.chat.thread")).toBeNull());
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(screen.getByText(/Tell me any goal/)).toBeInTheDocument();
});

test("attached notes go with the message", async () => {
  vi.mocked(documentsApi.list).mockResolvedValue([
    {
      id: "d1",
      title: "Biology notes",
      filename: "bio.pdf",
      page_count: 3,
      size_bytes: 10,
      goal_id: null,
      chunk_count: 3,
      created_at: "2026-12-04T09:00:00Z",
    },
  ]);
  const send = vi.spyOn(chatApi, "send").mockImplementation(
    emit([
      { event: "message", data: { text: "Enzymes lower activation energy [p. 2]." } },
      { event: "done", data: { thread_id: "u1:t2", goal_id: null } },
    ]),
  );
  renderWithProviders(<ChatPage />);
  fireEvent.click(screen.getByRole("button", { name: "Notes" }));
  fireEvent.click(await screen.findByRole("checkbox", { name: /Biology notes/ }));
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Explain enzymes from my notes" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByText("Enzymes lower activation energy [p. 2].")).toBeInTheDocument();
  expect(send).toHaveBeenCalledWith("Explain enzymes from my notes", null, expect.any(Function), ["d1"]);
});

test("multi-select questions send every picked option; picked-up facts and Book and do links show", async () => {
  localStorage.clear();
  vi.spyOn(chatApi, "send").mockImplementation(
    emit([
      { event: "status", data: { step: "Reading your message" } },
      { event: "picked_up", data: { facts: [{ key: "destination", value: "Dubai" }, { key: "budget", value: "₹80,000" }] } },
      {
        event: "questions",
        data: {
          round: 1,
          questions: [
            {
              id: "likes",
              text: "What do you enjoy on a trip?",
              kind: "choice",
              allow_free_text: true,
              multi_select: true,
              options: [
                { label: "Food", value: "food" },
                { label: "Beaches", value: "beaches" },
                { label: "Shopping", value: "shopping" },
              ],
            },
          ],
        },
      },
      { event: "done", data: { thread_id: "u1:t9", goal_id: null } },
    ]),
  );
  const resume = vi.spyOn(chatApi, "resume").mockImplementationOnce(
    emit([
      {
        event: "plan",
        data: {
          ...PLAN,
          title: "Dubai trip",
          links: [{ kind: "flight", label: "Flights BOM → DXB", url: "https://www.google.com/travel/flights?q=x", source: "template" }],
          budget: { total_inr: 80000, per_person: false, lines: [{ label: "Flights", percent: 40, amount_inr: 32000 }] },
        },
      },
      { event: "done", data: { thread_id: "u1:t9", goal_id: null } },
    ]),
  );

  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Dubai trip in December" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  expect(await screen.findByText("Here's what I picked up")).toBeInTheDocument();
  expect(screen.getByText("Dubai")).toBeInTheDocument();
  expect(screen.getByText("Pick all that apply")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Food" }));
  fireEvent.click(screen.getByRole("button", { name: "Shopping" }));
  expect(screen.getByRole("button", { name: "Food" })).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(screen.getByRole("button", { name: "Build my plan" }));
  expect(resume).toHaveBeenCalledWith("u1:t9", { answers: { likes: "food, shopping" } }, expect.any(Function));

  const card = within((await screen.findAllByRole("article", { name: "Plan preview" }))[0]);
  expect(card.getByRole("link", { name: /Flights BOM → DXB/ })).toHaveAttribute("href", "https://www.google.com/travel/flights?q=x");
  expect(card.getByText("₹32,000")).toBeInTheDocument();

  // the answered question card stays in the conversation with the picks
  expect(within(screen.getByRole("region", { name: "Your answers" })).getByText("Food, Shopping")).toBeInTheDocument();
});

test("'what I picked up' belongs to its message: a later message clears it (user test T3)", async () => {
  localStorage.clear();
  vi.spyOn(chatApi, "send")
    .mockImplementationOnce(
      emit([
        { event: "picked_up", data: { facts: [{ key: "destination", value: "Dubai" }] } },
        { event: "message", data: { text: "Lovely, Dubai it is." } },
        { event: "done", data: { thread_id: "u1:t7", goal_id: null } },
      ]),
    )
    .mockImplementationOnce(
      emit([
        { event: "message", data: { text: "A deadlock needs four conditions [p. 1]." } },
        { event: "done", data: { thread_id: "u1:t7", goal_id: null } },
      ]),
    );
  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Dubai trip" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByText("Here's what I picked up")).toBeInTheDocument();
  await screen.findByText("Lovely, Dubai it is.");
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Explain deadlocks from my notes" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByText("A deadlock needs four conditions [p. 1].")).toBeInTheDocument();
  expect(screen.queryByText("Here's what I picked up")).not.toBeInTheDocument();
});

test("'clear my day' shows the proposed moves with Approve, and approving applies them", async () => {
  const { planChangesApi } = await import("../api/pilotApi");
  const change: PlanChange = {
    id: "c1",
    status: "proposed",
    reason: "You cleared the rest of today",
    fits: true,
    leftover_minutes: 0,
    items: [
      {
        session_id: "s1",
        title: "GATE study",
        action: "move",
        before: { starts_at: "2026-12-09T12:30:00Z", ends_at: "2026-12-09T14:00:00Z" },
        kept: null,
        new: [{ starts_at: "2026-12-10T14:00:00Z", ends_at: "2026-12-10T15:30:00Z" }],
        minutes_done: 0,
        unplaced_minutes: 0,
        order_relaxed: false,
      },
    ],
  };
  vi.spyOn(chatApi, "send").mockImplementation(
    emit([
      { event: "message", data: { text: "Here's how I'd move the rest of today's sessions:" } },
      { event: "plan_change", data: change },
      { event: "done", data: { thread_id: "u1:t2", goal_id: null } },
    ]),
  );
  const act = vi.spyOn(planChangesApi, "act").mockResolvedValue({ ...change, status: "applied" });
  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "I'm sick today, clear everything" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  const card = within(await screen.findByRole("region", { name: "Re-plan" }));
  expect(card.getByText("1 session to move")).toBeInTheDocument();
  fireEvent.click(card.getByRole("button", { name: /Move them/ }));
  await waitFor(() => expect(act).toHaveBeenCalledWith("c1", "approve"));
  expect(await card.findByText("Moved 1 session")).toBeInTheDocument();
});

test("'Change my answers' reopens the card with my picks selected and asks for an updated plan", async () => {
  const QUESTIONS = {
    round: 1,
    questions: [
      {
        id: "level",
        text: "How much experience do you have?",
        kind: "choice" as const,
        allow_free_text: true,
        options: [
          { label: "New to this", value: "beginner" },
          { label: "Confident", value: "advanced" },
        ],
      },
    ],
  };
  vi.spyOn(chatApi, "send").mockImplementation(
    emit([
      { event: "questions", data: QUESTIONS },
      { event: "done", data: { thread_id: "u1:t1", goal_id: null } },
    ]),
  );
  const resume = vi.spyOn(chatApi, "resume").mockImplementation(
    emit([
      { event: "plan", data: PLAN },
      { event: "done", data: { thread_id: "u1:t1", goal_id: null } },
    ]),
  );
  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Crack GATE" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  fireEvent.click(await screen.findByRole("button", { name: "New to this" }));
  fireEvent.click(screen.getByRole("button", { name: "Build my plan" }));
  await screen.findAllByRole("article", { name: "Plan preview" });

  fireEvent.click(screen.getByRole("button", { name: "Change my answers" }));
  expect(screen.getByRole("button", { name: "New to this" })).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(screen.getByRole("button", { name: "Confident" }));
  fireEvent.click(screen.getByRole("button", { name: "Update my plan" }));
  expect(resume).toHaveBeenLastCalledWith("u1:t1", { answers: { level: "advanced" } }, expect.any(Function));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Update my plan" })).not.toBeInTheDocument());
});

test("questions can be answered as soon as 'done' arrives, even while the stream is still open", async () => {
  vi.spyOn(chatApi, "send").mockImplementation(async (...args: unknown[]) => {
    const onEvent = args.find((a) => typeof a === "function") as (e: ChatEvent) => void;
    onEvent({
      event: "questions",
      data: {
        round: 1,
        questions: [{ id: "level", text: "Level?", kind: "choice", allow_free_text: false, options: [{ label: "New", value: "beginner" }, { label: "Some", value: "intermediate" }] }],
      },
    });
    onEvent({ event: "done", data: { thread_id: "u1:t1", goal_id: null } });
    await new Promise(() => {}); // the server is still noting facts for memory on this stream
  });
  const resume = vi.spyOn(chatApi, "resume").mockImplementation(emit([{ event: "done", data: { thread_id: "u1:t1", goal_id: null } }]));
  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Crack GATE" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  fireEvent.click(await screen.findByRole("button", { name: "New" }));
  const build = screen.getByRole("button", { name: "Build my plan" });
  expect(build).toBeEnabled();
  fireEvent.click(build);
  await waitFor(() => expect(resume).toHaveBeenCalled());
});

test("the working line is not a paragraph, so the animation inside it is valid HTML (E14 bug 1)", async () => {
  vi.spyOn(chatApi, "send").mockImplementation((...args: unknown[]) => {
    const onEvent = args.find((a) => typeof a === "function") as (e: ChatEvent) => void;
    onEvent({ event: "status", data: { step: "Checking your request" } });
    return new Promise(() => {}); // the stream stays open, so the working line stays
  });
  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Run 5 km" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  const status = await screen.findByText("Checking your request…");
  expect(status.closest('[role="status"]')).toBe(status);
  expect(status.tagName).toBe("DIV");
  expect(status.closest("p")).toBeNull();
});

test("a step that comes back (the fix-up pass) is shown again without a duplicate key (E14 bug 3)", async () => {
  const errors = vi.spyOn(console, "error").mockImplementation(() => {});
  vi.spyOn(chatApi, "send").mockImplementation((...args: unknown[]) => {
    const onEvent = args.find((a) => typeof a === "function") as (e: ChatEvent) => void;
    for (const step of ["Building your plan", "Checking the plan", "Building your plan"]) onEvent({ event: "status", data: { step } });
    return new Promise(() => {});
  });
  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Run 5 km" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByText("Building your plan…");
  const steps = within(screen.getByRole("list", { name: "What AIm is doing" })).getAllByRole("listitem");
  expect(steps.map((li) => li.textContent)).toEqual(["✓ Building your plan", "✓ Checking the plan", "Building your plan"]);
  expect(errors.mock.calls.flat().join(" ")).not.toMatch(/same key/);
});

test("an early plan with an unsafe step leaves the screen while it is rewritten", async () => {
  vi.spyOn(chatApi, "send").mockImplementation(
    emit([
      { event: "plan", data: { ...PLAN, checking: true } },
      { event: "plan_withdrawn", data: {} },
      { event: "status", data: { step: "Improving the plan" } },
    ]),
  );
  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "x" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByRole("list", { name: "What AIm is doing" });
  expect(screen.queryAllByRole("article", { name: "Plan preview" })).toHaveLength(0);
});

test("the early plan shows at once; a refusal from the check takes it away", async () => {
  vi.spyOn(chatApi, "send").mockImplementation(
    emit([
      { event: "plan", data: { ...PLAN, checking: true } },
      { event: "message", data: { text: "I can't help plan that." } },
      { event: "done", data: { thread_id: "u1:t1", goal_id: null } },
    ]),
  );
  renderWithProviders(<ChatPage />);
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "x" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByText("I can't help plan that.")).toBeInTheDocument();
  expect(screen.queryAllByRole("article", { name: "Plan preview" })).toHaveLength(0);
});
