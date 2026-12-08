// useFacts.ts — What AIm remembers about the user (the "You" page): list, add, edit, delete.
// Called by: components/memory/MemorySection.tsx.  Calls: api/pilotApi.ts (meApi.facts...).
// Tested in: components/memory/MemorySection.test.tsx
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { meApi } from "../api/pilotApi";
import type { FactCategory } from "../types/api";

const KEY = ["facts"];

export const useFacts = () => useQuery({ queryKey: KEY, queryFn: meApi.facts });

export function useFactChanges() {
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: KEY });
  return {
    add: useMutation({
      mutationFn: (fact: { key: string; value: string; category: FactCategory }) => meApi.addFact(fact),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, value }: { id: string; value: string }) => meApi.updateFact(id, value),
      onSuccess: refresh,
    }),
    remove: useMutation({ mutationFn: (id: string) => meApi.deleteFact(id), onSuccess: refresh }),
  };
}
