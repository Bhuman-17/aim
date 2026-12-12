"""
disclaimers.py — The exact texts AIm shows for refusals, support and care notes (backend copy).

Called by: agents/safety_gate_agent.py, agents/critic_agent.py, services/plan_service.py
Calls:     nothing
Tested in: tests/unit/core/test_disclaimers.py (every text must appear word for word in docs/DISCLAIMERS.md)

Change the wording ONLY in docs/DISCLAIMERS.md, then copy it here and into
frontend/src/content/disclaimers.ts. The tests fail if they drift apart.
"""

from __future__ import annotations

PLAN_PREVIEW_LINE = "AI-generated plan · may contain mistakes · you're in control of what you follow."

CARE_NOTES = {
    "health": (
        "This is a general routine, not medical advice. If you have a health condition, are "
        "pregnant or take medicine, check with a doctor before starting."
    ),
    "money": "This is budgeting help, not financial advice.",
    "legal": (
        "This organises your steps. It isn't legal advice; a lawyer can tell you what applies to your case."
    ),
}

REFUSAL = (
    "That's not something I can help plan. If there's something else on your mind, like a trip, a study "
    "plan, your fitness or just your week, I'd love to help."
)

SUPPORT = (
    "I'm really sorry you're going through this. You don't have to handle it alone. You can talk to "
    "someone right now: in India, call Tele-MANAS on 14416 or 1-800-891-4416 (free, 24×7, many "
    "languages). If you're in immediate danger, call 112. "
    "I'm here if you'd like to talk about what's going on."
)
