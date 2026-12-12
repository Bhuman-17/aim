// ChatPage.tsx — Chat with AIm: tell it a goal, answer tap-option questions, approve the plan.
// Called by: App.tsx.  Calls: hooks/useChat.ts, components/chat/*.  Tested in: ChatPage.test.tsx.
// Notes (PDFs) attached with the picker go with every message until detached. With exactly one
// attached and its PDF kept, every "[p. N]" in AIm's answers opens that PDF at page N.
// Phones: one column. Laptops (≥1024 px): the plan preview sits beside the conversation.
// ?thread=ID opens a past chat with its whole history (answered question cards, earlier plan cards),
// ?new=... starts a new one; a message handed over from the Home
// composer (router state) is sent once. "Here's what I picked up" shows what AIm understood.
import { PageHeader } from "../components/common/PageHeader";
import { NEW_PLAN } from "../content/pages";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { ChatReplan } from "../components/chat/ChatReplan";
import { NotesPicker } from "../components/chat/NotesPicker";
import { FeedbackButtons } from "../components/chat/FeedbackButtons";
import { Animation, Celebration } from "../components/common/Animation";
import { PlanPreviewCard } from "../components/chat/PlanPreviewCard";
import { QuestionCard } from "../components/chat/QuestionCard";
import { VoiceButton, type SpokenReply } from "../components/chat/VoiceButton";
import { isApproval, planLine } from "../utils/voiceCommands";
import { AnsweredCard, PastPlanCard, ReplanNote } from "../components/chat/TranscriptCards";
import { CitedText } from "../components/notes/NoteCitation";
import { useChat } from "../hooks/useChat";

const EXAMPLES = ["Crack GATE by February", "Plan my sister's wedding on 14 Feb", "Run 5 km in 8 weeks"];

const FACT_LABELS: Record<string, string> = {
  origin: "From",
  destination: "To",
  start_date: "Starts",
  end_date: "Ends",
  deadline: "By",
  budget: "Budget",
  party: "Who's going",
  guests: "Guests",
  time_of_day: "Time of day",
  destination_country: "Country",
  travellers: "People",
  hours_per_week: "Hours a week",
  level: "Level",
};

// "budget_inr" -> "Budget", "hours_per_day" -> "Hours per day": a unit suffix is not part of the label
const factLabel = (key: string) =>
  FACT_LABELS[key] ??
  key
    .replace(/_(inr|usd|iso|text)$/i, "")
    .replace(/_/g, " ")
    .replace(/^./, (c) => c.toUpperCase());

/** Each ?thread / ?new link mounts a fresh conversation. */
export function ChatPage() {
  const [params] = useSearchParams();
  const key = params.get("thread") ?? params.get("new") ?? "current";
  return <Conversation key={key} thread={params.get("thread")} fresh={params.has("new")} />;
}

function Conversation({ thread, fresh }: { thread: string | null; fresh: boolean }) {
  const chat = useChat({ thread, fresh });
  const lastAnsweredId = [...chat.entries].reverse().find((e) => e.type === "answered")?.id;
  // "Talk to AIm": what was said goes to the chat like typed text; a clear "approve" approves the
  // waiting plan (the same as the button). The newest thing AIm said is what it speaks.
  const onSaid = (said: string) => {
    if (chat.plan && !chat.plan.checking && isApproval(said)) void chat.approve();
    else void chat.send(said, attached);
  };
  const lastReply = [...chat.entries].reverse().find((e) => e.type === "text" && e.role === "assistant");
  const spokenReply: SpokenReply | null = chat.plan
    ? { id: `plan-${chat.plan.title}-${chat.plan.steps.length}`, text: planLine(chat.plan.title, chat.plan.steps.length, chat.plan.fits) }
    : chat.questions
      ? { id: `q-${chat.questions.map((q) => q.id).join()}`, text: `A few quick questions. ${chat.questions.map((q) => q.text).join(" ")} Tap your answers.` }
      : lastReply?.type === "text"
        ? { id: lastReply.id, text: lastReply.text }
        : null;
  const location = useLocation();
  const navigate = useNavigate();
  const handed = useRef(false);
  const [draft, setDraft] = useState("");
  const [attached, setAttached] = useState<string[]>([]);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // "Reduce motion" users get a jump, not an animation (and a moving target can't be tapped mid-scroll).
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    endRef.current?.scrollIntoView?.({ behavior: reduce ? "auto" : "smooth", block: "end" });
  }, [chat.entries.length, chat.questions, chat.plan, chat.status]);

  // A message typed on the Home page: send it once, then drop it so a refresh doesn't resend.
  const handedMessage = (location.state as { message?: string } | null)?.message;
  useEffect(() => {
    if (handed.current || !handedMessage) return;
    handed.current = true;
    chat.send(handedMessage);
    navigate(location.pathname + location.search, { replace: true, state: null });
  }, [handedMessage, chat, navigate, location.pathname, location.search]);

  const submit = () => {
    chat.send(draft, attached);
    setDraft("");
  };

  return (
    <div className={`mx-auto grid gap-6 ${chat.plan ? "max-w-[1200px] lg:grid-cols-2" : "max-w-2xl"}`}>
      <section aria-label="Conversation" className="flex min-w-0 flex-col gap-4">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <PageHeader title={chat.title || NEW_PLAN.title} hint={NEW_PLAN.hint} />
          </div>
          {chat.entries.length > 0 && (
            <button className="min-h-11 px-2 text-sm text-muted underline" onClick={chat.startOver}>
              New conversation
            </button>
          )}
        </div>

        {chat.entries.length === 0 && (
          <div className="rounded-2xl border border-border bg-surface p-5">
            <p className="font-display text-xl font-semibold">
              What's your <span className="text-accent">AI</span>m?
            </p>
            <p className="mt-1 text-sm text-muted">Tell me any goal. I'll ask a few questions and fit a plan into your week.</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {EXAMPLES.map((example) => (
                <button
                  key={example}
                  className="min-h-11 rounded-full border border-border px-4 text-sm hover:border-accent"
                  onClick={() => chat.send(example, attached)}
                  disabled={chat.busy}
                >
                  {example}
                </button>
              ))}
            </div>
          </div>
        )}

        <ul className="flex flex-col gap-3" aria-live="polite">
          {chat.entries.map((entry) => {
            if (entry.type === "answered")
              return (
                <li key={entry.id}>
                  <AnsweredCard
                    questions={entry.questions}
                    answers={entry.answers}
                    onChange={
                      entry.id === lastAnsweredId && chat.plan && !chat.changing && !chat.busy ? chat.changeAnswers : undefined
                    }
                  />
                </li>
              );
            if (entry.type === "plan")
              return (
                <li key={entry.id}>
                  <PastPlanCard plan={entry.plan} outcome={entry.outcome} />
                </li>
              );
            if (entry.type === "replan")
              return (
                <li key={entry.id} className="flex">
                  <ReplanNote change={entry.change} />
                </li>
              );
            const index = chat.lines.indexOf(entry);
            return (
              <li
                key={entry.id}
                className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2 ${
                  entry.role === "user" ? "self-end bg-accent text-white" : "self-start border border-border bg-surface"
                }`}
              >
                {entry.role === "user" || attached.length !== 1 ? (
                  entry.text
                ) : (
                  <CitedText text={entry.text} documentId={attached[0]} />
                )}
                {entry.role === "assistant" && !chat.busy && (
                  <div className="mt-2 whitespace-normal">
                    <FeedbackButtons kind="answer" excerpt={answerExcerpt(chat.lines, index)} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>

        {chat.pickedUp.length > 0 && (
          <div className="rounded-2xl border border-accent-line bg-accent-soft p-3">
            <p className="text-xs font-semibold text-accent-ink">Here's what I picked up</p>
            <ul className="mt-2 flex flex-wrap gap-1.5">
              {chat.pickedUp.map((f) => (
                <li key={f.key} className="rounded-full border border-accent-line bg-surface px-3 py-1 text-xs text-ink">
                  <span className="text-muted">{factLabel(f.key)}:</span> {f.value}
                </li>
              ))}
            </ul>
          </div>
        )}

        {chat.busy && chat.steps.length > 0 && (
          <ol aria-label="What AIm is doing" className="flex flex-wrap gap-1.5">
            {chat.steps.map((step, i) => {
              const current = i === chat.steps.length - 1;
              return (
                <li
                  key={`${i}-${step}`} // a step can come back (the fix-up pass): the list only grows
                  className={`rounded-full border px-3 py-1 text-xs ${
                    current ? "aim-shim border-accent-line bg-accent-soft text-accent-ink" : "border-success-line bg-success-soft text-success-ink"
                  }`}
                >
                  {current ? step : `✓ ${step}`}
                </li>
              );
            })}
          </ol>
        )}
        {chat.status && (
          <div role="status" className="flex items-center gap-2 text-sm text-muted">
            <Animation name="plane" className="h-10 w-10 flex-none" />
            {chat.status}…
          </div>
        )}
        <Celebration burst={chat.celebrate} />
        {chat.error && (
          <p role="alert" className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
            {chat.error}
          </p>
        )}
        {chat.booked && (
          <p className="rounded-lg bg-success-soft px-3 py-2 text-sm text-success-ink">
            Booked. <Link to="/calendar" className="underline">See it in your calendar</Link>
          </p>
        )}
        {chat.replan && <ChatReplan key={chat.replan.id} change={chat.replan} onClose={chat.closeReplan} />}
        {chat.questions && (
          <QuestionCard
            key={chat.changing ? "change" : "ask"}
            questions={chat.questions}
            disabled={chat.busy}
            onSubmit={chat.answer}
            initial={chat.changing ?? undefined}
            onCancel={chat.changing ? chat.cancelChange : undefined}
            assumed={chat.changing ? [] : chat.questionMeta.assumed}
            optional={!chat.changing && chat.questionMeta.optional}
          />
        )}
        {chat.plan && (
          <div className="lg:hidden">
            <PlanPreviewCard plan={chat.plan} disabled={chat.busy} onApprove={chat.approve} onChange={chat.change} />
          </div>
        )}
        <div ref={endRef} />

        <NotesPicker attached={attached} onChange={setAttached} disabled={chat.busy} />
        <form
          className="flex gap-2 rounded-2xl border border-border bg-surface p-2"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <label htmlFor="chat-input" className="sr-only">
            Message AIm
          </label>
          <input
            id="chat-input"
            value={draft}
            maxLength={2000}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={attached.length > 0 ? "Ask about your notes, or tell me a goal…" : "Tell me a goal…"}
            className="min-h-11 min-w-0 flex-1 rounded-xl px-3 outline-none"
          />
          <VoiceButton onSaid={onSaid} reply={spokenReply} disabled={chat.busy} />
          <button
            disabled={chat.busy || !draft.trim()}
            className="min-h-11 rounded-xl bg-accent px-5 font-medium text-white disabled:opacity-50"
          >
            Send
          </button>
        </form>
      </section>

      {chat.plan && (
        <aside className="hidden lg:block">
          <div className="sticky top-8">
            <PlanPreviewCard plan={chat.plan} disabled={chat.busy} onApprove={chat.approve} onChange={chat.change} />
          </div>
        </aside>
      )}
    </div>
  );
}

/** What a 👎 on an answer shares with reviewers: the user's message before it and AIm's reply. */
function answerExcerpt(lines: { role: string; text: string }[], index: number): string {
  const asked = [...lines.slice(0, index)].reverse().find((l) => l.role === "user");
  const reply = `AIm: ${lines[index].text}`;
  return asked ? `Me: ${asked.text}\n${reply}` : reply;
}
