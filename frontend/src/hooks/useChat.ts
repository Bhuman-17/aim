// useChat.ts — The chat's state: messages, the questions or plan AIm is waiting on, progress, errors.
// Called by: pages/ChatPage.tsx.  Calls: api/chatApi.ts.  Tested in: pages/ChatPage.test.tsx.
// The thread id is kept in sessionStorage; after a page refresh the conversation (messages and the
// questions or plan AIm is waiting on) is loaded again from the server. After a plan is booked,
// the calendar and goals caches are refreshed.
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../api/apiClient";
import { chatApi } from "../api/chatApi";
import type { ChatEvent, PlanPreview, Question, ResumeBody } from "../types/api";

export interface ChatLine {
  id: number;
  role: "user" | "assistant";
  text: string;
}

const THREAD_KEY = "aim.chat.thread";

export function useChat() {
  const client = useQueryClient();
  const [lines, setLines] = useState<ChatLine[]>([]);
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [plan, setPlan] = useState<PlanPreview | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [booked, setBooked] = useState(false);
  const threadId = useRef<string | null>(sessionStorage.getItem(THREAD_KEY));
  const nextId = useRef(0);

  // After a refresh: show the conversation again (only once, and only if nothing was typed yet).
  useEffect(() => {
    const id = threadId.current;
    if (!id) return;
    let cancelled = false;
    setStatus("Loading your conversation");
    chatApi
      .history(id)
      .then((h) => {
        if (cancelled) return;
        setLines((current) =>
          current.length > 0 ? current : h.lines.map((line) => ({ id: nextId.current++, role: line.role, text: line.text })),
        );
        setQuestions(h.questions);
        setPlan(h.plan);
        setBooked(Boolean(h.goal_id));
      })
      .catch((e) => {
        if (cancelled) return;
        if (e instanceof ApiError && e.status === 404) {
          sessionStorage.removeItem(THREAD_KEY); // the conversation is gone: start fresh
          threadId.current = null;
        } else {
          setError("Your conversation couldn't be loaded. You can start a new one.");
        }
      })
      .finally(() => !cancelled && setStatus(null));
    return () => {
      cancelled = true;
    };
  }, []);

  const addLine = (role: ChatLine["role"], text: string) =>
    setLines((current) => [...current, { id: nextId.current++, role, text }]);

  const onEvent = useCallback(
    (e: ChatEvent) => {
      switch (e.event) {
        case "status":
          setStatus(e.data.step);
          break;
        case "message":
          addLine("assistant", e.data.text);
          break;
        case "questions":
          setQuestions(e.data.questions);
          break;
        case "plan":
          setPlan(e.data);
          break;
        case "error":
          setError(e.data.message);
          break;
        case "done":
          threadId.current = e.data.thread_id;
          sessionStorage.setItem(THREAD_KEY, e.data.thread_id);
          if (e.data.goal_id) {
            setBooked(true);
            setPlan(null);
            client.invalidateQueries({ queryKey: ["calendar"] });
            client.invalidateQueries({ queryKey: ["free-slots"] });
            client.invalidateQueries({ queryKey: ["goals"] });
          }
          break;
      }
    },
    [client],
  );

  const run = useCallback(async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      await work();
    } catch {
      setError("AIm couldn't be reached. Check your connection and try again.");
    } finally {
      setBusy(false);
      setStatus(null);
    }
  }, []);

  /** `documentIds`: the notes attached in the composer (AIm searches only those). */
  const send = (text: string, documentIds: string[] = []) => {
    const message = text.trim();
    if (!message || busy) return;
    addLine("user", message);
    setQuestions(null);
    setPlan(null);
    setBooked(false);
    return run(() => chatApi.send(message, threadId.current, onEvent, documentIds));
  };

  const resume = (body: ResumeBody) => {
    if (!threadId.current || busy) return;
    const id = threadId.current;
    return run(() => chatApi.resume(id, body, onEvent));
  };

  return {
    lines,
    questions,
    plan,
    status,
    error,
    busy,
    booked,
    send,
    answer: (answers: Record<string, string>) => {
      setQuestions(null);
      return resume({ answers });
    },
    approve: () => resume({ approve: true }),
    change: (feedback: string) => {
      addLine("user", feedback);
      setPlan(null);
      return resume({ feedback });
    },
    startOver: () => {
      sessionStorage.removeItem(THREAD_KEY);
      threadId.current = null;
      setLines([]);
      setQuestions(null);
      setPlan(null);
      setBooked(false);
      setError(null);
    },
  };
}
