// NotesPicker.test.tsx — Your notes: attach / detach PDFs in the chat, upload one, delete one in Settings,
// and the plan card citing "Your notes · title, p. N". The documents API is mocked.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "../../api/apiClient";
import { documentsApi } from "../../api/documentsApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { NoteDocument, PlanPreview } from "../../types/api";
import { NotesList } from "../notes/NotesList";
import { MAX_ATTACHED, NotesPicker } from "./NotesPicker";
import { PlanPreviewCard } from "./PlanPreviewCard";

const doc = (id: string, title: string): NoteDocument => ({
  id,
  title,
  filename: `${title}.pdf`,
  page_count: 12,
  size_bytes: 1000,
  goal_id: null,
  chunk_count: 20,
  created_at: "2026-12-04T09:00:00Z",
});

const BIO = doc("d1", "Biology notes");

function Harness({ onChange }: { onChange: (ids: string[]) => void }) {
  const [attached, setAttached] = useState<string[]>([]);
  return (
    <NotesPicker
      attached={attached}
      onChange={(ids) => {
        setAttached(ids);
        onChange(ids);
      }}
    />
  );
}

beforeEach(() => vi.restoreAllMocks());

test("pick an uploaded PDF, see its chip, then detach it", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([BIO, doc("d2", "Chemistry")]);
  const changes = vi.fn();
  renderWithProviders(<Harness onChange={changes} />);

  fireEvent.click(screen.getByRole("button", { name: "Notes" }));
  fireEvent.click(await screen.findByRole("checkbox", { name: /Biology notes/ }));
  expect(changes).toHaveBeenLastCalledWith(["d1"]);
  expect(screen.getByRole("button", { name: "Notes (1)" })).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Detach Biology notes" }));
  expect(changes).toHaveBeenLastCalledWith([]);
});

test("an uploaded PDF is attached at once; a server refusal is shown", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([]);
  const upload = vi.spyOn(documentsApi, "upload").mockResolvedValueOnce(BIO);
  const changes = vi.fn();
  renderWithProviders(<Harness onChange={changes} />);
  fireEvent.click(screen.getByRole("button", { name: "Notes" }));

  const file = new File(["%PDF-1.4"], "Biology notes.pdf", { type: "application/pdf" });
  fireEvent.change(screen.getByLabelText("Upload a PDF"), { target: { files: [file] } });
  await waitFor(() => expect(changes).toHaveBeenLastCalledWith(["d1"]));
  expect(upload.mock.calls[0][0]).toBe(file);

  upload.mockRejectedValueOnce(new Error("No text found in that PDF (scanned pages aren't supported yet)."));
  fireEvent.change(screen.getByLabelText("Upload a PDF"), { target: { files: [file] } });
  expect(await screen.findByRole("alert")).toHaveTextContent("No text found");

  upload.mockRejectedValueOnce(new ApiError(429, "limit_reached", "AIm has reached its AI limit for today."));
  fireEvent.change(screen.getByLabelText("Upload a PDF"), { target: { files: [file] } });
  expect(await screen.findByText("AIm has reached its AI limit for today.")).toHaveAttribute("role", "status");
  expect(screen.queryByRole("alert")).toBeNull(); // the earlier error is cleared, nothing red
});

test(`no more than ${MAX_ATTACHED} notes can be attached`, async () => {
  const docs = Array.from({ length: MAX_ATTACHED + 1 }, (_, i) => doc(`d${i}`, `Notes ${i}`));
  vi.spyOn(documentsApi, "list").mockResolvedValue(docs);
  renderWithProviders(<Harness onChange={() => {}} />);
  fireEvent.click(screen.getByRole("button", { name: "Notes" }));
  for (const d of docs.slice(0, MAX_ATTACHED)) {
    fireEvent.click(await screen.findByRole("checkbox", { name: new RegExp(d.title) }));
  }
  expect(screen.getByRole("checkbox", { name: new RegExp(`Notes ${MAX_ATTACHED}`) })).toBeDisabled();
});

test("Settings lists your notes and deletes one after a second tap", async () => {
  vi.spyOn(documentsApi, "list").mockResolvedValue([BIO]);
  const remove = vi.spyOn(documentsApi, "remove").mockResolvedValue(undefined);
  renderWithProviders(<NotesList />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete Biology notes" }));
  expect(remove).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(remove).toHaveBeenCalledWith("d1"));
});

test("a step based on your notes cites the document and page", () => {
  const plan: PlanPreview = {
    title: "Biology exam",
    domain: "exam prep",
    plan_shape: "effort",
    summary: "",
    steps: [
      {
        position: 1,
        title: "Learn enzymes",
        description: "Read the chapter.",
        est_minutes: 90,
        optional: false,
        source_ref: { kind: "document", document_id: "d1", title: "Biology notes", page: 2 },
        latest_by: null,
      },
    ],
    sessions: [],
    fits: true,
    needed_minutes: 90,
    available_minutes: 600,
    leftover_minutes: 510,
    options: [],
    ends_on: "2027-01-31T18:30:00Z",
    care_area: null,
    care_note: null,
    disclaimer: "AI-generated",
    flags: [],
  };
  renderWithProviders(<PlanPreviewCard plan={plan} onApprove={() => {}} onChange={() => {}} />);
  expect(screen.getByText("Your notes · Biology notes, p. 2")).toBeInTheDocument();
  expect(screen.queryByText("No source found")).not.toBeInTheDocument();
});
