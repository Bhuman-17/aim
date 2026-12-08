// NoteCitation.test.tsx — [p. N] citations open your own kept PDF at page N; documents without a kept
// file stay plain text; a failed link shows a short message; Open in "Your notes"; the upload note.
// The documents API is mocked (no network).
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "../../api/apiClient";
import { documentsApi } from "../../api/documentsApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { NoteDocument } from "../../types/api";
import { NotesPicker } from "../chat/NotesPicker";
import { CitedText, NoteCitation } from "./NoteCitation";
import { NotesList } from "./NotesList";

const doc = (id: string, has_file: boolean): NoteDocument => ({
  id,
  title: id === "kept" ? "Biology notes" : "Old notes",
  filename: "notes.pdf",
  page_count: 12,
  size_bytes: 1000,
  goal_id: null,
  chunk_count: 20,
  created_at: "2026-12-04T09:00:00Z",
  has_file,
});

const SIGNED = "https://bucket.example/users/u1/documents/kept.pdf?X-Amz-Signature=abc";
let tab: { opener: unknown; location: { href: string }; close: ReturnType<typeof vi.fn> };

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(documentsApi, "list").mockResolvedValue([doc("kept", true), doc("old", false)]);
  tab = { opener: window, location: { href: "" }, close: vi.fn() };
  vi.spyOn(window, "open").mockReturnValue(tab as unknown as Window);
});
afterEach(() => vi.restoreAllMocks());

test("a citation of a kept PDF opens it at that page, in a new tab opened inside the click", async () => {
  const link = vi.spyOn(documentsApi, "fileLink").mockResolvedValue({ url: SIGNED, expires_in: 300 });
  renderWithProviders(<CitedText text="Enzymes lower activation energy [p. 2], see also [p. 7]." documentId="kept" />);

  fireEvent.click(await screen.findByRole("button", { name: "[p. 7]" }));
  expect(window.open).toHaveBeenCalledWith("", "_blank"); // before the request, so it isn't blocked
  await waitFor(() => expect(tab.location.href).toBe(`${SIGNED}#page=7`));
  expect(link).toHaveBeenCalledWith("kept");
  expect(tab.opener).toBeNull();
  expect(screen.getByRole("button", { name: "[p. 2]" })).toBeInTheDocument();
  expect(screen.getByText(/Enzymes lower activation energy/)).toBeInTheDocument();
});

test("documents without a kept file (older uploads, no storage) stay plain text", async () => {
  renderWithProviders(
    <>
      <CitedText text="Osmosis moves water [p. 4]." documentId="old" />
      <NoteCitation documentId="old" page={4}>
        Your notes · Old notes, p. 4
      </NoteCitation>
    </>,
  );
  expect(await screen.findByText("Osmosis moves water [p. 4].")).toBeInTheDocument();
  await waitFor(() => expect(documentsApi.list).toHaveBeenCalled());
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.getByText("Your notes · Old notes, p. 4")).toBeInTheDocument();
});

test("when the link can't be made, the tab closes and a short message shows", async () => {
  vi.spyOn(documentsApi, "fileLink").mockRejectedValue(
    new ApiError(404, "no_file", "This document has no saved PDF to open."),
  );
  renderWithProviders(
    <NoteCitation documentId="kept" page={3}>
      Your notes · Biology notes, p. 3
    </NoteCitation>,
  );
  fireEvent.click(await screen.findByRole("button", { name: "Your notes · Biology notes, p. 3" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("no saved PDF");
  expect(tab.close).toHaveBeenCalled();
});

test("Your notes: Open appears only for kept PDFs", async () => {
  vi.spyOn(documentsApi, "fileLink").mockResolvedValue({ url: SIGNED, expires_in: 300 });
  renderWithProviders(<NotesList />);
  fireEvent.click(await screen.findByRole("button", { name: "Open Biology notes" }));
  await waitFor(() => expect(tab.location.href).toBe(SIGNED)); // no page: the first page
  expect(screen.queryByRole("button", { name: "Open Old notes" })).toBeNull();
});

test("an upload whose PDF couldn't be kept says so, calmly", async () => {
  vi.spyOn(documentsApi, "upload").mockResolvedValue({
    ...doc("new", false),
    note: "Your notes were added, but the PDF itself couldn't be saved, so citations won't open it.",
  });
  renderWithProviders(<NotesPicker attached={[]} onChange={() => {}} />);
  fireEvent.click(screen.getByRole("button", { name: "Notes" }));
  const input = screen.getByLabelText("Upload a PDF");
  fireEvent.change(input, { target: { files: [new File(["%PDF"], "bio.pdf", { type: "application/pdf" })] } });
  expect(await screen.findByRole("status")).toHaveTextContent("couldn't be saved");
  expect(screen.queryByRole("alert")).toBeNull();
});
