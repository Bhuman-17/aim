// AskFiles.test.tsx — The Library's "Ask your files" box and "Ask about this file": the question goes to the
// chat in a new thread (ask_files on; one file's id when asked about one file), the answer shows with its
// citation, Enter submits, errors are shown. The chat and documents APIs are mocked.
// Called by: vitest.  Calls: pages/NotesPage.tsx, components/notes/AskFiles.tsx.  Tested in: this file.
import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { chatApi } from "../../api/chatApi";
import { documentsApi } from "../../api/documentsApi";
import { NotesPage } from "../../pages/NotesPage";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { ChatEvent, NoteDocument } from "../../types/api";

const GUIDE: NoteDocument = {
  id: "d1",
  title: "AIm 10K Training Guide",
  filename: "AIm_10K_Training_Guide.pdf",
  page_count: 3,
  size_bytes: 1000,
  goal_id: null,
  chunk_count: 6,
  created_at: "2026-12-12T09:00:00Z",
};

beforeEach(() => vi.restoreAllMocks());

function reply(text: string) {
  return vi
    .spyOn(chatApi, "send")
    .mockImplementation(async (_m, _t, onEvent: (e: ChatEvent) => void) => {
      onEvent({ event: "message", data: { text } });
      onEvent({ event: "done", data: { thread_id: "u1:t9", goal_id: null } });
    });
}

test("Ask your files: Enter sends the question to a new chat about the whole Library and shows the cited answer", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([GUIDE]);
  const send = reply(
    "10 minutes: a brisk walk and leg swings [AIm 10K Training Guide, p. 1].",
  );
  renderWithProviders(<NotesPage />);

  const box = await screen.findByRole("textbox", { name: "Ask your files" });
  fireEvent.change(box, {
    target: { value: "How long should my warm-up be?" },
  });
  fireEvent.submit(box.closest("form")!);

  expect(
    await screen.findByText(/\[AIm 10K Training Guide, p\. 1\]/),
  ).toBeInTheDocument();
  expect(send.mock.calls[0][0]).toBe("How long should my warm-up be?");
  expect(send.mock.calls[0][1]).toBeNull(); // a new chat
  expect(send.mock.calls[0][3]).toEqual([]); // the whole Library
  expect(send.mock.calls[0][5]).toBe(true); // ask_files
  expect(
    screen.getByRole("link", { name: "Continue in the chat" }),
  ).toHaveAttribute("href", "/plans/new?thread=u1%3At9");
});

test("Ask about this file limits the question to that file", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([GUIDE]);
  const send = reply("Usually 60-70 min [p. 3].");
  renderWithProviders(<NotesPage />);

  fireEvent.click(
    await screen.findByRole("button", {
      name: "Ask about this file: AIm 10K Training Guide",
    }),
  );
  const box = screen.getByRole("textbox", {
    name: "Ask about AIm 10K Training Guide",
  });
  expect(box).toHaveFocus();
  fireEvent.change(box, {
    target: { value: "How long does a first 10K take?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Ask" }));

  expect(
    await screen.findByText("Usually 60-70 min [p. 3]."),
  ).toBeInTheDocument();
  expect(send.mock.calls[0][3]).toEqual(["d1"]);
  fireEvent.click(screen.getByRole("button", { name: "Ask all files" }));
  expect(
    screen.getByRole("textbox", { name: "Ask your files" }),
  ).toBeInTheDocument();
});

test("a failed answer says so; with no files there is no ask box", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([GUIDE]);
  vi.spyOn(chatApi, "send").mockImplementation(
    async (_m, _t, onEvent: (e: ChatEvent) => void) => {
      onEvent({
        event: "error",
        data: { message: "You've used today's AI requests." },
      });
    },
  );
  renderWithProviders(<NotesPage />);
  const box = await screen.findByRole("textbox", { name: "Ask your files" });
  fireEvent.change(box, { target: { value: "intervals?" } });
  fireEvent.submit(box.closest("form")!);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "You've used today's AI requests.",
  );
});

test("no files: no ask box", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([]);
  renderWithProviders(<NotesPage />);
  expect(await screen.findByText("No notes yet")).toBeInTheDocument();
  expect(
    screen.queryByRole("textbox", { name: "Ask your files" }),
  ).not.toBeInTheDocument();
});
