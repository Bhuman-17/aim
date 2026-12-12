// useChat.ts — The chat's state: what it shows (entries: messages, answered question cards, earlier plan
// cards, re-plans), the questions or plan AIm is waiting on, progress, errors.
// Called by: pages/ChatPage.tsx.  Calls: api/chatApi.ts, utils/chatTranscript.ts.
// Tested in: pages/ChatPage.test.tsx, utils/chatTranscript.test.ts.
// `thread` opens a past chat (?thread=ID from Recent chats or the Chats page); `fresh` starts a new one.
// `steps` lists the agents' progress chips of the current run; `pickedUp` is what AIm understood.
// The thread id is kept in sessionStorage; on open or after a refresh the whole conversation is loaded
// from the server (its transcript, migration 0016), including answered question cards and plan cards.
// After a plan is booked, the calendar and goals caches are refreshed; after every turn, the chat list.
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "../api/apiClient";
import { chatApi } from "../api/chatApi";
import type { ChatEvent, PickedUpFact, PlanChange, PlanPreview, Question, QuestionMeta, ResumeBody } from "../types/api";
import { entriesFromItems, type ChatEntry, type TextEntry } from "../utils/chatTranscript";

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
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [title, setTitle] = useState<string | null>(null);
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [questionMeta, setQuestionMeta] = useState<QuestionMeta>({ assumed: [], optional: false });
  const [lastAnswers, setLastAnswers] = useState<{ questions: Question[]; answers: Record<string, string> } | null>(null);
  const [plan, setPlan] = useState<PlanPreview | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [booked, setBooked] = useState(false);
  const [celebrate, setCelebrate] = useState(0); // goes up when a plan is booked now (not on reload)
  const [steps, setSteps] = useState<string[]>([]);
  const [pickedUp, setPickedUp] = useState<PickedUpFact[]>([]);
  const [replan, setReplan] = useState<PlanChange | null>(null);
  const [changing, setChanging] = useState<Record<string, string> | null>(null); // "Change my answers" open
  const started = useRef(false);
  const runId = useRef(0); // each send/resume; only the latest one may clear "busy"
  const doneRun = useRef(-1); // the run whose "done" arrived
  const threadId = useRef<string | null>(null);
  if (!started.current) {
    started.current = true;
    threadId.current = firstThread(options);
  }
  const nextId = useRef(0);
  const newId = () => nextId.current++;
  const planRef = useRef<PlanPreview | null>(null);
  planRef.current = plan;
  const questionsRef = useRef<Question[] | null>(null);
  questionsRef.current = questions;

  // Opening a chat or after a refresh: show the whole conversation again (only if nothing was typed yet).
  useEffect(() => {
    const id = threadId.current;
    if (!id) return;
    let cancelled = false;
    setStatus("Loading your conversation");
    chatApi
      .history(id)
      .then((h) => {
        if (cancelled) return;
        const ids = () => nextId.current++;
        const rebuilt = h.items?.length ? entriesFromItems(h.items, ids) : null;
        const fallback: ChatEntry[] = h.lines.map((line) => ({ id: ids(), type: "text", role: line.role, text: line.text }));
        setEntries((current) => (current.length > 0 ? current : (rebuilt?.entries ?? fallback)));
        setTitle(h.title ?? null);
        setQuestions(h.questions ?? rebuilt?.openQuestions ?? null);
        setQuestionMeta({ assumed: h.assumed ?? [], optional: Boolean(h.optional) });
        setPlan(h.plan ?? null); // the server's preview is rebuilt against today's calendar
        setBooked(Boolean(h.goal_id));
        setPickedUp(h.picked_up?.length ? h.picked_up : (rebuilt?.pickedUp ?? []));
        const answered = [...(rebuilt?.entries ?? [])].reverse().find((e) => e.type === "answered");
        if (answered?.type === "answered") setLastAnswers({ questions: answered.questions, answers: answered.answers });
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

  const add = (entry: ChatEntry) => setEntries((current) => [...current, entry]);
  const addText = (role: TextEntry["role"], text: string) => add({ id: newId(), type: "text", role, text });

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
          setPlan((current) => (current?.checking ? null : current)); // the check refused the early plan
          setEntries((current) => [...current, { id: nextId.current++, type: "text", role: "assistant", text: e.data.text }]);
          break;
        case "questions":
          setQuestions(e.data.questions);
          setQuestionMeta({ assumed: e.data.assumed ?? [], optional: Boolean(e.data.optional) });
          break;
        case "plan":
          setPlan(e.data);
          break;
        case "plan_withdrawn":
          setPlan((current) => (current?.checking ? null : current)); // its unsafe step is being rewritten
          break;
        case "plan_change":
          setReplan(e.data);
          setEntries((current) => [...current, { id: nextId.current++, type: "replan", change: e.data }]);
          client.invalidateQueries({ queryKey: ["calendar"] });
          break;
        case "error":
          setError(e.data.message);
          break;
        case "done":
          // The answer is complete: the user can tap and type again at once. The server may still be
          // noting facts for memory on this stream; that must not keep the chat busy.
          doneRun.current = runId.current;
          setBusy(false);
          setStatus(null);
          threadId.current = e.data.thread_id;
          sessionStorage.setItem(THREAD_KEY, e.data.thread_id);
          client.invalidateQueries({ queryKey: ["chats"] });
          if (e.data.goal_id) {
            const bookedPlan = planRef.current;
            if (bookedPlan) setEntries((current) => [...current, { id: nextId.current++, type: "plan", plan: bookedPlan, outcome: "booked" }]);
            setBooked(true);
            setPickedUp([]); // the plan is booked: "what I picked up" belonged to it (user test T3)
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
    const id = ++runId.current;
    setBusy(true);
    setError(null);
    setStatus(null);
    setSteps([]);
    try {
      await work();
    } catch {
      // a stream cut off after its "done" lost nothing the user needs
      if (doneRun.current !== id) setError("AIm couldn't be reached. Check your connection and try again.");
    } finally {
      if (runId.current === id) {
        setBusy(false); // a newer run owns the busy state once it has started
        setStatus(null);
      }
    }
  }, []);

  /** `documentIds`: the notes attached in the composer (AIm searches only those). */
  const send = (text: string, documentIds: string[] = []) => {
    const message = text.trim();
    if (!message || busy) return;
    const open = planRef.current;
    if (open) add({ id: newId(), type: "plan", plan: open, outcome: "earlier" });
    addText("user", message);
    setQuestions(null);
    setPlan(null);
    setBooked(false);
    setPickedUp([]); // a new message gets its own "what I picked up" (it stayed below later answers)
    return run(() => chatApi.send(message, threadId.current, onEvent, documentIds));
  };

  const resume = (body: ResumeBody) => {
    if (!threadId.current || busy) return;
    const id = threadId.current;
    return run(() => chatApi.resume(id, body, onEvent));
  };

  const lines = useMemo(() => entries.filter((e): e is TextEntry => e.type === "text"), [entries]);

  return {
    entries,
    lines,
    title,
    questions,
    questionMeta,
    lastAnswers,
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
      const asked = questionsRef.current;
      const open = planRef.current;
      if (open) {
        add({ id: newId(), type: "plan", plan: open, outcome: "changed" }); // "Change my answers"
        setPlan(null);
      }
      const skipped = questionMeta.optional && Object.keys(answers).length === 0;
      if (asked && !skipped) {
        const shown = asked.filter((q) => answers[q.id]);
        add({ id: newId(), type: "answered", questions: shown, answers });
        if (!questionMeta.optional) setLastAnswers({ questions: asked, answers });
      }
      setQuestionMeta({ assumed: [], optional: false });
      setQuestions(null);
      setChanging(null);
      return resume({ answers });
    },
    /** The answers AIm is showing again for a change (null when the card isn't open). */
    changing,
    /** Reopen the last question card with the earlier picks selected; the plan waits meanwhile. */
    changeAnswers: () => {
      if (!lastAnswers || !planRef.current || busy) return;
      setQuestions(lastAnswers.questions);
      setChanging(lastAnswers.answers);
    },
    cancelChange: () => {
      setQuestions(null);
      setChanging(null);
    },
    approve: () => resume({ approve: true }),
    change: (feedback: string) => {
      const open = planRef.current;
      if (open) add({ id: newId(), type: "plan", plan: open, outcome: "changed" });
      addText("user", feedback);
      setPlan(null);
      return resume({ feedback });
    },
    startOver: () => {
      sessionStorage.removeItem(THREAD_KEY);
      threadId.current = null;
      setEntries([]);
      setTitle(null);
      setPickedUp([]);
      setSteps([]);
      setQuestions(null);
      setLastAnswers(null);
      setChanging(null);
      setPlan(null);
      setBooked(false);
      setError(null);
    },
  };
}
