// useChat.ts — The chat's state: messages, the questions or plan AIm is waiting on, progress, errors.
// Called by: pages/ChatPage.tsx.  Calls: api/chatApi.ts, utils/recentChats.ts.
// Tested in: pages/ChatPage.test.tsx.
// `thread` opens a recent chat (sidebar link ?thread=ID); `fresh` starts a new one (?new=...).
// `steps` lists the agents' progress chips of the current run; `pickedUp` is what AIm understood.
// The thread id is kept in sessionStorage; after a page refresh the conversation (messages and the
// questions or plan AIm is waiting on) is loaded again from the server. After a plan is booked,
// the calendar and goals caches are refreshed.
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../api/apiClient";
import { chatApi } from "../api/chatApi";
import type { ChatEvent, PickedUpFact, PlanChange, PlanPreview, Question, ResumeBody } from "../types/api";
import { rememberChat } from "../utils/recentChats";

export interface ChatLine {
  id: number;
  role: "user" | "assistant";
  text: string;
}

const THREAD_KEY = "aim.chat.thread";

export interface ChatOptions {
  thread?: string | null;
  fresh?: boolean;
}

function firstThread({ thread, fresh }: ChatOptions): string | null {
  if (thread) {
    sessionStorage.setItem(THREAD_KEY, thread);
    return thread;
  }
  if (fresh) {
    sessionStorage.removeItem(THREAD_KEY);
    return null;
  }
  return sessionStorage.getItem(THREAD_KEY);
}

export function useChat(options: ChatOptions = {}) {
  const client = useQueryClient();
  const [lines, setLines] = useState<ChatLine[]>([]);
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [plan, setPlan] = useState<PlanPreview | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [booked, setBooked] = useState(false);
  const [celebrate, setCelebrate] = useState(0); // goes up when a plan is booked now (not on reload)
  const [steps, setSteps] = useState<string[]>([]);
  const [pickedUp, setPickedUp] = useState<PickedUpFact[]>([]);
  const [replan, setReplan] = useState<PlanChange | null>(null);
  const started = useRef(false);
  const threadId = useRef<string | null>(null);
  if (!started.current) {
    started.current = true;
    threadId.current = firstThread(options);
  }
  const firstMessage = useRef<string | null>(null);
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
        setPickedUp(h.picked_up ?? []);
        const first = h.lines.find((l) => l.role === "user");
        if (first) rememberChat(id, first.text);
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
          setSteps((s) => (s.at(-1) === e.data.step ? s : [...s, e.data.step]));
          break;
        case "picked_up":
          setPickedUp(e.data.facts);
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
        case "plan_change":
          setReplan(e.data);
          client.invalidateQueries({ queryKey: ["calendar"] });
          break;
        case "error":
          setError(e.data.message);
          break;
        case "done":
          threadId.current = e.data.thread_id;
          sessionStorage.setItem(THREAD_KEY, e.data.thread_id);
          if (firstMessage.current) rememberChat(e.data.thread_id, firstMessage.current);
          if (e.data.goal_id) {
            setBooked(true);
            setCelebrate((n) => n + 1);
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
    setSteps([]);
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
    if (!threadId.current) firstMessage.current = message;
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
    celebrate,
    steps,
    pickedUp,
    replan,
    closeReplan: () => setReplan(null),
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
      firstMessage.current = null;
      setLines([]);
      setPickedUp([]);
      setSteps([]);
      setQuestions(null);
      setPlan(null);
      setBooked(false);
      setError(null);
    },
  };
}
