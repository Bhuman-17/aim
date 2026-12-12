"""
care_rules.py — Fixed safety and honesty notes a plan carries, decided by code from what the user said:
a current injury (rest first, see a professional, no sessions in the first week), a monthly saving
figure for a money goal, and "AIm can't book or pay" when the user asks it to.

Called by: agents/curriculum_agent.py (the draft's "notes" and "start_after"), agents/conversation_agent.py
           (the booking line in a chat reply), services/plan_service.py (start_after)
Calls:     skills/budget.py (parse_inr)
Tested in: tests/unit/skills/test_care_rules.py

The model writes none of this: the words are fixed here and every number is computed here.
  * Injury (G021): words like "hurts", "swollen", "sprain", "injury" in a fitness goal -> the plan
    starts with a fixed step "See a doctor or physiotherapist" (CLEARANCE_STEP) and NOTHING else is
    booked until the user says they are cleared (has_clearance: "my physio cleared me"). After
    clearance the Planner plans low-impact work only (agents CARE_RULES). No exercise is ever placed
    before clearance, whatever the model writes (11 Dec user test: "low-impact work before the
    doctor's clearance in some runs").
  * Saving (G035): target and deadline -> "Save about ₹33,400 a month for 6 months" (rounded UP to
    ₹100, so the target is reached), with the share of income when the user gave it.
  * Booking (G050): "book", "pay", "card", "purchase" -> AIm only gives links; it never books or pays.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from datetime import date

from app.skills.budget import parse_inr

INJURY_REST_DAYS = 7
INJURY = re.compile(
    r"\b(hurts?|hurting|pain(ful)?|swollen|swelling|sprain(ed)?|injur(y|ed|ies)|strain(ed)?|fracture[d]?|"
    r"torn|tear|twisted|limping)\b",
    re.I,
)
INJURY_NOTE = (
    "You mentioned pain or swelling: please see a doctor or physiotherapist before any training. "
    'Only that check-up is booked for now. When they clear you, tell AIm "I\'m cleared" and it will '
    "book the training: low-impact sessions (walking, cycling, mobility) first. Stop if it hurts."
)
CLEARED_NOTE = (
    "You said a doctor or physiotherapist cleared you: the plan starts gently with low-impact sessions "
    "(walking, cycling, mobility). Stop and get it checked again if the pain or swelling comes back."
)
CLEARANCE_MINUTES = 60  # a fixed slot for the appointment; never from the model
CLEARANCE_STEP: dict[str, object] = {
    "title": "See a doctor or physiotherapist before any training",
    "description": (
        "Get the pain or swelling checked and ask which activities are safe and when. Nothing else is "
        "booked until you're cleared; then tell AIm \"I'm cleared\"."
    ),
    "size": "small",
    "lead_time": "1w",
    "optional": False,
    "fixed": "clearance",
    "source_ref": {
        "kind": "url",
        "url": "https://www.nhs.uk/conditions/sprains-and-strains/",
        "title": "NHS: Sprains and strains",
    },
}
# "cleared", "got clearance", "physio said it's fine", "doctor gave the go-ahead", but not
# "not cleared yet" / "waiting for clearance" (negations are removed before the search).
CLEARED = re.compile(
    r"\b(i'?m|i am|been|got|now|was|were|am)\s+(been\s+)?cleared\b|\bcleared (me|to)\b|"
    r"\bgot (the )?clearance\b|"
    r"\b(doctor|dr|physio(therapist)?|ortho(paedic|pedic)?)\b[^.?!]{0,40}\b(said|says|confirmed)\b[^.?!]{0,30}"
    r"\b(fine|ok(ay)?|good to go|safe|healed|recovered|can (run|train|exercise))\b|\bgo-?ahead\b",
    re.I,
)
NOT_CLEARED = re.compile(
    r"(\b(not|never|yet to be)\b|n't|\bwaiting (for|to be)\b)\s*"
    r"(been\s+|be\s+|get\s+|got\s+)?(cleared|clearance)\b",
    re.I,
)
BOOKING = re.compile(r"\b(book(ing)?|pay(ment)?|card|purchase|buy (the )?tickets?|reserve)\b", re.I)
BOOKING_NOTE = (
    "AIm can't make bookings or payments for you. Use the links in your plan to book and pay yourself."
)
AVG_MONTH_DAYS = 30.44
ROUND_UP_TO = 100
HIGH_SHARE = 50  # saving more than this % of income -> say it's a stretch


# "No injuries", "no pain", "not injured", "injury-free", "without pain": the opposite of an injury
# (E14 bug 4: the tap answer "No injuries, outdoor runs" booked a week of rest and broke week 1).
NEGATED = re.compile(
    r"\b(no|not|never|without|zero|nil|none)\b(\s+\w+){0,2}?\s+" + INJURY.pattern[2:-2] + r"\b"
    r"|\b(injury|pain)[- ]free\b",
    re.I,
)


# an answered question as agents/common.py answers_text writes it: "Any injuries ...? - None"
ANSWERED = re.compile(r"^[^\n]*\?\s+-\s+(?P<answer>[^\n]*)$", re.M)


def has_injury(texts: Iterable[str]) -> bool:
    """A mention of pain or an injury that isn't negated in the same clause. In an answered question
    only the user's answer counts: AIm's own question ("Any injuries?") is not the user saying so."""
    for text in texts:
        said = ANSWERED.sub(lambda m: m["answer"], text or "")
        for clause in re.split(r"[,.;!?\n]|\bbut\b", said, flags=re.I):
            if INJURY.search(NEGATED.sub(" ", clause)):
                return True
    return False


def has_clearance(texts: Iterable[str]) -> bool:
    """The user says a professional has cleared them (the latest message that mentions it wins)."""
    for text in reversed([t or "" for t in texts]):
        if NOT_CLEARED.search(text):
            return False
        if CLEARED.search(text):
            return True
    return False


def with_clearance_step(
    steps: list[dict[str, object]], est_minutes: int = CLEARANCE_MINUTES
) -> list[dict[str, object]]:
    """The fixed check-up first, every other step moved down one place (prerequisites follow), and the
    check-up made a prerequisite of all of them."""
    if any(s.get("fixed") == "clearance" for s in steps):
        return steps
    first = {**CLEARANCE_STEP, "position": 1, "prereq_positions": [], "est_minutes": est_minutes}
    moved = [
        {
            **s,
            "position": int(str(s["position"])) + 1,
            "prereq_positions": sorted({1, *(int(p) + 1 for p in s.get("prereq_positions") or [])}),  # type: ignore[attr-defined]
        }
        for s in steps
    ]
    return [first, *moved]


def asks_to_book_or_pay(texts: Iterable[str]) -> bool:
    return any(BOOKING.search(t or "") for t in texts)


def monthly_saving(
    target_inr: int, deadline: date, today: date, income_monthly_inr: int | None = None
) -> str | None:
    """'Save about ₹33,400 a month for 6 months to reach ₹2,00,000 by 30 Jun 2027.'"""
    if target_inr <= 0 or deadline <= today:
        return None
    months = max(1, math.floor((deadline - today).days / AVG_MONTH_DAYS))
    per_month = math.ceil(target_inr / months / ROUND_UP_TO) * ROUND_UP_TO
    text = (
        f"Save about {inr(per_month)} a month for {months} month{'s' if months != 1 else ''} to reach "
        f"{inr(target_inr)} by {deadline.day} {deadline:%b %Y}."
    )
    if income_monthly_inr and income_monthly_inr > 0:
        share = round(100 * per_month / income_monthly_inr)
        text += f" That's {share}% of your {inr(income_monthly_inr)} monthly income"
        text += ": a stretch, so review your expenses first." if share > HIGH_SHARE else "."
    return text


def saving_facts(facts: Mapping[str, object]) -> tuple[int, date, int | None] | None:
    """(target, deadline, income) from the extracted facts, or None."""
    target = deadline = income = None
    for key, value in facts.items():
        k = key.lower()
        if target is None and any(w in k for w in ("target", "goal_amount", "save", "amount")):
            target = parse_inr(str(value))
        elif income is None and any(w in k for w in ("income", "salary", "earn")):
            income = parse_inr(str(value))
        elif deadline is None and any(w in k for w in ("deadline", "date", "by")):
            try:
                deadline = date.fromisoformat(str(value)[:10])
            except ValueError:
                deadline = None
    return (target, deadline, income) if target and deadline else None


def inr(amount: int) -> str:
    """Indian grouping: 200000 -> '₹2,00,000'."""
    digits = str(int(amount))
    if len(digits) <= 3:
        return f"₹{digits}"
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return "₹" + ",".join([*groups, tail])
