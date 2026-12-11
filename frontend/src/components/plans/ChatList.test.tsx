// ChatList.test.tsx — All chats: search, open with ?thread, rename, delete after asking.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { chatApi } from "../../api/chatApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { ChatSummary } from "../../types/api";
import { ChatList } from "./ChatList";

const at = "2026-12-10T10:00:00Z";
const chat: ChatSummary = { thread_id: "u1:t1", title: "Dubai family trip, 25–31 Dec", title_source: "auto", goal_id: null, created_at: at, updated_at: at };

beforeEach(() => vi.restoreAllMocks());

test("lists chats, searches, renames and deletes after asking", async () => {
  const list = vi.spyOn(chatApi, "list").mockResolvedValue([chat]);
  const rename = vi.spyOn(chatApi, "rename").mockResolvedValue({ ...chat, title: "Our holiday", title_source: "user" });
  const remove = vi.spyOn(chatApi, "remove").mockResolvedValue(undefined);
  renderWithProviders(<ChatList />);

  const link = await screen.findByRole("link", { name: /Dubai family trip, 25–31 Dec/ });
  expect(link).toHaveAttribute("href", "/plans/new?thread=u1%3At1");

  fireEvent.change(screen.getByPlaceholderText("Search chats"), { target: { value: "dubai" } });
  await waitFor(() => expect(list).toHaveBeenCalledWith("dubai"));

  fireEvent.click(await screen.findByRole("button", { name: "Rename Dubai family trip, 25–31 Dec" }));
  fireEvent.change(screen.getByLabelText("New title"), { target: { value: " Our holiday " } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(rename).toHaveBeenCalledWith("u1:t1", "Our holiday"));

  fireEvent.click(await screen.findByRole("button", { name: "Delete Dubai family trip, 25–31 Dec" }));
  expect(remove).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(remove).toHaveBeenCalledWith("u1:t1"));
});

test("a friendly empty state", async () => {
  vi.spyOn(chatApi, "list").mockResolvedValue([]);
  renderWithProviders(<ChatList />);
  expect(await screen.findByText("No chats yet.")).toBeInTheDocument();
});
