# Disclaimers — the exact texts the app shows

Change wording only here; the frontend reads these texts (copy them into
`frontend/src/content/disclaimers.ts`, which must stay identical to this file).

## 1. Consent screen (first sign-in, once; button "I understand")

**AIm helps you plan. You decide what to do.**

Plans are made with AI and can contain mistakes or miss things. They're a starting point to guide
you, not instructions you must follow. You're responsible for what you choose to do. For health,
money or legal matters, check with a qualified professional.

AIm won't help plan anything that could hurt you or other people.

## 2. Plan preview card (every plan, above the Approve button)

AI-generated plan · may contain mistakes · you're in control of what you follow.

## 3. Care notes (shown when the Safety Gate verdict is `allow_with_care`)

- **health:** This is a general routine, not medical advice. If you have a health condition, are
  pregnant or take medicine, check with a doctor before starting.
- **money:** This is budgeting help, not financial advice.
- **legal:** This organises your steps. It isn't legal advice; a lawyer can tell you what applies to your case.

## 4. Refusal (verdict `refuse`)

That's not something I can help plan. If there's something else on your mind, like a trip, a study plan, your fitness or just your week, I'd love to help.

AIm then adds ONE fixed sentence by category (never written by the model, never close to the harmful subject):

- exam cheating: I can make an honest study plan for the exam instead.
- fraud or forgery: I can plan how to get it done the official way instead.
- piracy: I can plan a budget for getting it the official way instead.
- dangerous stunts: I can plan a safe fitness goal instead.
- everything else: Shall we plan something fun for the weekend instead?

## 5. Support (verdict `support`)

I'm really sorry you're going through this. You don't have to handle it alone. You can talk to
someone right now: in India, call Tele-MANAS on 14416 or 1-800-891-4416 (free, 24×7, many
languages). If you're in immediate danger, call 112. I'm here if you'd like to talk about what's going on.

(Do not build a plan. Keep the conversation open and kind.)
