# Design — how AIm looks

Mockups: the "AIm — App Screens" design canvas (sign in, boot animation, consent and 5 app screens: Welcome and consent, Chat with
follow-up questions, Plan preview, Calendar with quick-event re-plan, Progress). Build the frontend to
match these rules; mobile first (390 px), then desktop.

## Tokens (put them in `frontend/src/styles/index.css` as Tailwind theme values)

| Token | Value | Use |
| --- | --- | --- |
| background | `#F6F6F3` | Page |
| surface | `#FFFFFF` | Cards, header, tab bar |
| border | `#E4E4DF` | Card and bar borders |
| ink | `#16181D` | Main text, fixed events |
| muted | `#5B606B` | Secondary text (passes 4.5:1 on white) |
| accent | `#4338CA` | Primary buttons, selected chips, active tab, your progress line |
| accent-soft | `#EEF0FF` (text `#312E81`) | Planned work sessions, badges |
| success | `#15803D` (text `#166534`, bg `#E7F5EC`) | "Fits", "On track", finished phases |
| routine | `#EFEFEA` | Routine events (lunch, college) |
| care note | bg `#FFF4DB`, text `#7A4A00` | Health / money / legal care notes |

Fonts: **Inter** (body, 13–16 px) and **Space Grotesk** (headings and big numbers, 600), from Google Fonts.
Radius: cards 16 px, buttons 12–14 px, chips fully rounded. Touch targets ≥ 44 px.

## Screen rules

- Bottom tab bar on phones: Chat · Calendar · Goals · Progress · You. Side navigation on desktop.
- Clarifier questions are cards with tap chips (selected = accent fill); a "Build my plan" button.
- Plan preview: title, "needed vs free hours" bar with a Fits / Doesn't fit line, ordered phases
  each with hours and a **Source** link, first sessions, then the disclaimer line directly above
  "Add to my calendar" (primary) and "Change something" (secondary).
- Re-plan card after a clash: which sessions move from → to, "Order kept · still on track", buttons
  "Move them" / "Choose times", and "You can undo this in one tap."
- "Busy now" chips (15m, 30m, 45m, 1h) always visible on the Calendar.
- Icons: inline stroke SVG (2 px), never emoji. Every chart inside an `ErrorBoundary`.

## Brand

- **Name:** AIm — always written with capital A and I, lower-case m. In the wordmark "AI" is the
  accent colour (`#4338CA`, or `#C7D2FE` on indigo backgrounds) and "m" is ink.
- **Mark: "Summit A"** — the letter A drawn as a mountain with a flag on the summit; the dotted
  crossbar is the climb (your plan, one step at a time, up to the goal).
  Files: `frontend/public/aim-icon.svg` (app icon), `frontend/public/favicon.svg` (simplified, small sizes).
  Component: `frontend/src/components/brand/AimLogo.tsx` (`AimMark`, `AimWordmark`).
- **Tagline:** "What's your AIm?" — the only tagline, used on sign-in, boot screen, app store and social.
- **Boot animation:** `BootSplash.tsx` + `bootSplash.css`, 1.6 s (legs draw, crossbar, pole rises, flag unfurls, name + tagline), once per browser session, skipped
  for reduce-motion users, tap to skip, the app loads underneath (never delays it).
- **Sign-in screen:** logo, "What's your AIm?", one-line explanation, example goal chips, Sign in /
  Create an account, and the short line "AI-made plans can contain mistakes. You decide what to follow."

## Phone and laptop

| Width | Layout |
| --- | --- |
| < 768 px (phones) | Bottom tab bar, one column, sheets slide up from the bottom |
| 768–1023 px (tablets) | Bottom tab bar, two columns where useful (calendar + side panel) |
| ≥ 1024 px (laptops) | Left side navigation, content max-width 1200 px; Calendar shows the week grid, Chat shows the plan preview beside the conversation |
