// documentsApi.ts — Your notes: upload a PDF (multipart), list them, delete one.
// Called by: hooks/useDocuments.ts.  Calls: api/wake.ts fetchWithWakeup with apiClient's auth token;
// apiClient.apiRequest.
// Tested in: components/chat/NotesPicker.test.tsx (mocked).
// Upload sends FormData, so the browser sets the multipart Content-Type itself (not JSON).
import type { NoteDocument } from "../types/api";
import { API_URL, ApiError, apiRequest, authHeaders } from "./apiClient";
import { fetchWithWakeup } from "./wake";

export const MAX_UPLOAD_MB = 15;

export const documentsApi = {
  list: () => apiRequest<NoteDocument[]>("/documents"),
  remove: (documentId: string) => apiRequest<void>(`/documents/${documentId}`, { method: "DELETE" }),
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
