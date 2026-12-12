// NotesPage.test.tsx — The Library: a clear Upload button, honest wording (PDFs only), the new file listed.
// The documents API is mocked.
import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { documentsApi } from "../api/documentsApi";
import { renderWithProviders } from "../test/renderWithProviders";
import type { NoteDocument } from "../types/api";
import { NotesPage } from "./NotesPage";

const SHEET: NoteDocument = {
  id: "d1",
  title: "Photosynthesis",
  filename: "Photosynthesis.pdf",
  page_count: 1,
  size_bytes: 1000,
  goal_id: null,
  chunk_count: 3,
  created_at: "2026-12-12T09:00:00Z",
};

beforeEach(() => vi.restoreAllMocks());

test("a PDF is uploaded from the Library and listed; photos are not promised", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValueOnce([]).mockResolvedValue([SHEET]);
  const upload = vi.spyOn(documentsApi, "upload").mockResolvedValue(SHEET);
  const { container } = renderWithProviders(<NotesPage />);

  expect(screen.getByRole("button", { name: "Upload a PDF" })).toBeVisible();
  expect(container.textContent).not.toMatch(/photo|screenshot/i);
  const file = new File(["%PDF-1.4"], "Photosynthesis.pdf", { type: "application/pdf" });
  fireEvent.change(screen.getByLabelText("Upload a PDF", { selector: "input" }), { target: { files: [file] } });

  expect(await screen.findByText("Photosynthesis")).toBeInTheDocument();
  expect(screen.getByText(/^1 page ·/)).toBeInTheDocument();
  expect(upload.mock.calls[0][0]).toBe(file);
});
