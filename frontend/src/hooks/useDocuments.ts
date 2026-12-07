// useDocuments.ts — Data hooks for your notes (uploaded PDFs): list, upload, delete.
// Called by: components/chat/NotesPicker.tsx, pages/SettingsPage.tsx.  Calls: api/documentsApi.ts.
// Tested in: components/chat/NotesPicker.test.tsx.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { documentsApi } from "../api/documentsApi";

export const useDocuments = () => useQuery({ queryKey: ["documents"], queryFn: documentsApi.list });

export function useUploadDocument() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => documentsApi.upload(file),
    onSuccess: () => client.invalidateQueries({ queryKey: ["documents"] }),
  });
}

export function useDeleteDocument() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.remove(documentId),
    onSuccess: () => client.invalidateQueries({ queryKey: ["documents"] }),
  });
}
