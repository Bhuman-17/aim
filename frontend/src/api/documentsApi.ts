// documentsApi.ts — Your notes: upload a PDF (multipart), list them, attach one to a plan, delete one, get a
// link to open one.
// Called by: hooks/useDocuments.ts.  Calls: api/wake.ts fetchWithWakeup with apiClient's auth token;
// apiClient.apiRequest.
// Tested in: components/chat/NotesPicker.test.tsx (mocked).
// Upload sends FormData, so the browser sets the multipart Content-Type itself (not JSON).
import type { NoteDocument, NoteFileLink } from "../types/api";
import { API_URL, ApiError, apiRequest, authHeaders } from "./apiClient";
import { fetchWithWakeup } from "./wake";

export const MAX_UPLOAD_MB = 15;

export const documentsApi = {
  list: () => apiRequest<NoteDocument[]>("/documents"),
  remove: (documentId: string) => apiRequest<void>(`/documents/${documentId}`, { method: "DELETE" }),
  /** "Use it for this plan anyway": attach your own file to one of your plans. */
  attach: (documentId: string, goalId: string) =>
    apiRequest<NoteDocument>(`/documents/${documentId}`, { method: "PATCH", body: JSON.stringify({ goal_id: goalId }) }),
  /** A 5-minute signed link to your own kept PDF (404 when it wasn't kept or isn't yours). */
  fileLink: (documentId: string) => apiRequest<NoteFileLink>(`/documents/${documentId}/file`),
  upload: async (file: File, goalId?: string): Promise<NoteDocument> => {
    const form = new FormData();
    form.append("file", file);
    if (goalId) form.append("goal_id", goalId);
    const headers = await authHeaders();
    delete headers["Content-Type"]; // the browser adds multipart/form-data with its boundary
    const response = await fetchWithWakeup(`${API_URL}/documents`, { method: "POST", headers, body: form });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new ApiError(response.status, body.code ?? "error", body.message ?? "That file couldn't be uploaded.");
    }
    return (await response.json()) as NoteDocument;
  },
};
