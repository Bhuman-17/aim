// useNotifications.ts — What AIm did on its own (Autopilot moves), refreshed every minute, plus Undo.
// Called by: components/notifications/NotificationsBell.tsx.  Calls: api/pilotApi.ts.
// Tested in: components/notifications/NotificationsBell.test.tsx
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { meApi, planChangesApi } from "../api/pilotApi";

const KEY = ["notifications"];

export const useNotifications = () =>
  useQuery({ queryKey: KEY, queryFn: meApi.notifications, refetchInterval: 60_000 });

export function useNotificationActions() {
  const client = useQueryClient();
  return {
    markRead: useMutation({
      mutationFn: (id?: string) => meApi.markRead(id),
      onSuccess: (data) => client.setQueryData(KEY, data),
    }),
    undo: useMutation({
      mutationFn: (changeId: string) => planChangesApi.act(changeId, "undo"),
      onSuccess: () => {
        client.invalidateQueries({ queryKey: KEY });
        client.invalidateQueries({ queryKey: ["calendar"] });
        client.invalidateQueries({ queryKey: ["free-slots"] });
      },
    }),
  };
}
