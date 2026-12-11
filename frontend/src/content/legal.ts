// legal.ts — The texts of AIm's legal pages: Privacy policy, Terms of use, AI disclaimer, Contact and support.
// They are TEMPLATES written from how AIm actually works (docs/ARCHITECTURE.md): have them reviewed before
// relying on them legally. The AI disclaimer quotes content/disclaimers.ts word for word.
// Called by: pages/LegalPage.tsx.  Tested in: pages/LegalPage.test.tsx, e2e/legal.spec.ts.
import { CARE_NOTES, CONSENT_BODY, PLAN_PREVIEW_LINE } from "./disclaimers";

export const TEMPLATE_NOTE = "Template, review before relying on it legally.";
export const LAST_UPDATED = "10 December 2026";

export interface LegalSection {
  heading: string;
  paragraphs?: string[];
  list?: string[];
  /** Show the support email (GET /public/contact, from SUPPORT_EMAIL on the server). */
  supportEmail?: boolean;
}

export interface LegalDoc {
  slug: "privacy" | "terms" | "ai-disclaimer" | "contact";
  title: string;
  intro: string;
  sections: LegalSection[];
}

/** Every outside service AIm uses, and what it receives. Named on the Privacy page. */
export const PROVIDERS: { name: string; role: string }[] = [
  { name: "OpenAI", role: "the AI models: your messages, answers and plan drafts are sent to write questions, plans and replies, and for the safety check." },
  { name: "Auth0", role: "sign-in: your email address and the sign-in details your login method gives (for example your Google name)." },
  { name: "Neon", role: "the database (Postgres) that stores your account, goals, plans, calendar and chats." },
  { name: "Cloudflare R2", role: "file storage for PDFs you attach as notes." },
  { name: "Langfuse", role: "quality tracing: how each plan was built (timings, scores, the kind of goal and the steps), to find and fix mistakes. Email addresses, phone numbers and names are removed and long passages you wrote are cut short before anything is sent. The safety check is never traced, only its verdict category." },
  { name: "ElevenLabs", role: "voice, only when you use \"Talk to AIm\": your speech is turned into text and replies are read aloud." },
  { name: "Tavily and Exa", role: "web search: short search queries made from your goal (for example \"GATE CSE syllabus\") to find sources for plan steps." },
  { name: "Unsplash", role: "photos for plan headers and trip days: a short query such as a place or activity, never your name or your messages." },
  { name: "Render and Vercel", role: "hosting of AIm's server and web app (they see technical request data such as IP addresses)." },
  { name: "Sentry (if switched on)", role: "error reports: the page or route and the error type, with what you typed removed." },
];

export const LEGAL_DOCS: LegalDoc[] = [
  {
    slug: "privacy",
    title: "Privacy policy",
    intro: "What AIm keeps about you, why, who helps run it, and how to get it deleted.",
    sections: [
      {
        heading: "What AIm keeps",
        list: [
          "Your account: email address, the name you chose, time zone, and your settings.",
          "What you plan: goals, your answers to AIm's questions, plans, steps, sources and your progress.",
          "Your calendar inside AIm: events you add and the work sessions AIm schedules.",
          "Your chats with AIm, so you can continue them later.",
          "PDF notes you attach, and the text AIm reads from them to cite pages.",
          "Things you ask AIm to remember about you (you can see and delete them on the You page).",
          "Team details if you use Teams: team name, members and shared goals. Teammates see only when you're busy, never what your personal events are.",
        ],
      },
      {
        heading: "Why",
        paragraphs: [
          "Only to plan with you: to ask useful questions, build and re-plan your schedule, remind you if you asked for reminders, and keep the service safe and working. AIm does not sell your data and does not show ads.",
        ],
      },
      {
        heading: "Who helps run AIm",
        paragraphs: ["These services process data for AIm. Each receives only what it needs for its job:"],
        list: PROVIDERS.map((p) => `${p.name}: ${p.role}`),
      },
      {
        heading: "On your device",
        paragraphs: [
          "AIm stores your sign-in session and a few small choices (for example that you've seen the welcome screen) in your browser's local storage. There are no advertising or tracking cookies.",
        ],
      },
      {
        heading: "How long, and deleting it",
        paragraphs: [
          "Your data is kept while you have an account. On the You page, \"Delete my account\" removes your goals, plans, calendar, chats, notes and account. Teams you own are deleted; in teams you only joined, your membership is removed and other people's data stays.",
          "Copies held by the services above (for example quality traces or backups) are removed on their own schedules.",
        ],
      },
      {
        heading: "Security",
        paragraphs: [
          "Every table in the database has row-level security, so one person's rows can't be read with another person's sign-in. Connections are encrypted. No system is perfect: tell us if you find a problem (see Contact).",
        ],
      },
      {
        heading: "Your rights",
        paragraphs: [
          "You can see, correct, download (ask us) and delete your data. Depending on where you live (for example India's Digital Personal Data Protection Act or the GDPR), you may have more rights; contact us to use them.",
        ],
      },
    ],
  },
  {
    slug: "terms",
    title: "Terms of use",
    intro: "The rules for using AIm. By signing in and accepting the consent screen you agree to them.",
    sections: [
      {
        heading: "What AIm is",
        paragraphs: [
          "AIm is an AI planning assistant. It suggests plans and schedules. It is not a doctor, financial adviser, lawyer or any other professional, and it does not act for you outside the app.",
        ],
      },
      {
        heading: "Your choices",
        paragraphs: [
          "Plans are suggestions. You decide what to follow, and you are responsible for what you do. Check sources and important facts (dates, fees, rules) yourself.",
        ],
      },
      {
        heading: "Acceptable use",
        paragraphs: ["Don't use AIm to plan anything that harms people or breaks the law. AIm refuses such goals. Also don't:"],
        list: [
          "try to get around the safety checks, or reach other people's data;",
          "overload or attack the service, or scrape it;",
          "upload files you don't have the right to use.",
        ],
      },
      {
        heading: "Your content",
        paragraphs: [
          "What you write and upload stays yours. You let AIm use it only to run the service for you (see the Privacy policy).",
        ],
      },
      {
        heading: "Availability",
        paragraphs: [
          "AIm is offered as it is, and may change, pause or stop. Daily limits on AI use keep it affordable. We'll try to give notice of big changes.",
        ],
      },
      {
        heading: "Liability",
        paragraphs: [
          "As far as the law allows, AIm is not liable for losses from following, or not following, a plan, or from mistakes in AI-generated content.",
        ],
      },
      {
        heading: "Ending",
        paragraphs: ["You can delete your account at any time on the You page. Accounts that break these terms may be suspended."],
      },
    ],
  },
  {
    slug: "ai-disclaimer",
    title: "AI disclaimer",
    intro: "How to read what AIm makes. These are the same words AIm shows in the app.",
    sections: [
      { heading: "Before you start", paragraphs: CONSENT_BODY },
      { heading: "On every plan", paragraphs: [PLAN_PREVIEW_LINE] },
      {
        heading: "Health, money and legal goals",
        paragraphs: ["When a goal touches these areas, AIm plans only the safe version and adds a note:"],
        list: [CARE_NOTES.health, CARE_NOTES.money, CARE_NOTES.legal],
      },
      {
        heading: "Where the numbers come from",
        paragraphs: [
          "Minutes, dates, budgets and schedules are worked out by AIm's own tested code, not made up by the AI model. Each step shows a source (a web page or a page of your notes) so you can check it.",
        ],
      },
    ],
  },
  {
    slug: "contact",
    title: "Contact and support",
    intro: "Questions, problems, or a request about your data.",
    sections: [
      {
        heading: "In the app",
        paragraphs: [
          "Use the thumbs-down on a plan to tell us what was wrong; it goes straight to the people who review plan quality.",
        ],
      },
      {
        heading: "By email",
        supportEmail: true,
        paragraphs: [
          "For a privacy request, write \"Privacy\" in the subject and send it from the email address you sign in with.",
        ],
      },
      {
        heading: "If you're struggling",
        paragraphs: [
          "AIm is not a crisis service. In India you can call Tele-MANAS on 14416 or 1-800-891-4416 (free, 24×7). Elsewhere, contact your local emergency number.",
        ],
      },
    ],
  },
];

export const legalDoc = (slug: string | undefined) => LEGAL_DOCS.find((d) => d.slug === slug);
