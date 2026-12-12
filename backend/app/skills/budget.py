"""
budget.py — Reads the budget the user stated and splits it with a playbook's fixed percentages.

Called by: agents/curriculum_agent.py (the Planner puts the breakdown on the draft)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_budget.py

The model never invents money: the total is the user's own number ("₹3 lakh", "15k each") and the
split comes from the playbook's `budget_split` table. Amounts are whole rupees; the rounding
remainder goes to the last line so the lines always add up to the total.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

UNITS = {
    "k": 1_000,
    "thousand": 1_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "l": 100_000,
    "crore": 10_000_000,
    "cr": 10_000_000,
}
_AMOUNT = re.compile(r"(\d+(?:[.,]\d+)*)\s*(k|thousand|lakhs?|lac|l|crore|cr)?\b", re.IGNORECASE)
PER_PERSON = re.compile(r"\b(each|per person|per head|pp|a head)\b", re.IGNORECASE)


@dataclass(frozen=True)
class BudgetLine:
    label: str
    percent: int
    amount_inr: int


@dataclass(frozen=True)
class Budget:
    total_inr: int
    per_person: bool
    lines: list[BudgetLine] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "total_inr": self.total_inr,
            "per_person": self.per_person,
            "lines": [line.__dict__ for line in self.lines],
        }


_RANGE = re.compile(
    r"(\d+(?:[.,]\d+)*)\s*(?:-|–|to)\s*(\d+(?:[.,]\d+)*)\s*(k|thousand|lakhs?|lac|l|crore|cr)\b",
    re.IGNORECASE,
)


def _clean(text: str) -> str:
    return text.replace("₹", " ").replace("Rs.", " ").replace("Rs", " ")


def inr_range(text: str | int | float | None) -> tuple[int, int] | None:
    """'10-20k' -> (10000, 20000): a unit after a range counts for both ends; one amount -> (n, n)."""
    if isinstance(text, str):
        both = _RANGE.search(_clean(text))
        if both:
            unit = UNITS[both.group(3).lower()]
            low, high = (int(round(float(g.replace(",", "")) * unit)) for g in both.group(1, 2))
            return (min(low, high), max(low, high)) if low > 0 else None
    one = parse_inr(text)
    return (one, one) if one else None


def parse_inr(text: str | int | float | None) -> int | None:
    """'₹3 lakh' -> 300000, '15k' -> 15000, '2,50,000' -> 250000, 300000 -> 300000; '10-20k' -> 10000."""
    if text is None or isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return int(text) if text > 0 else None
    both = _RANGE.search(_clean(text))
    if both:
        return inr_range(text)[0]  # type: ignore[index]
    match = _AMOUNT.search(_clean(text))
    if not match:
        return None
    number, unit = match.group(1), (match.group(2) or "").lower()
    if unit:
        value = float(number.replace(",", ""))
    else:
        value = float(number.replace(",", "")) if "," in number else float(number)
    amount = int(round(value * UNITS.get(unit, 1)))
    return amount if amount > 0 else None


def stated_budget(facts: Mapping[str, object]) -> tuple[int, bool] | None:
    """(amount, per_person) from the extracted facts, or None when the user gave no budget."""
    for key, value in facts.items():
        if "budget" not in key.lower():
            continue
        amount = parse_inr(value if isinstance(value, (int, float)) else str(value))
        if amount:
            per_person = "per_person" in key.lower() or bool(PER_PERSON.search(str(value)))
            return amount, per_person
    return None


PER_NIGHT = re.compile(r"(?:\b(?:a|per|each)\s+|/\s*)night\b|\bnightly\b", re.IGNORECASE)
_MONEY = re.compile(
    r"₹|\brs\.?\s*\d|\bbudget\b.*\d|\d\s*(?:k|thousand|lakhs?|lac|crore|rupees|rs|inr)\b", re.IGNORECASE
)


def with_answered_budget(facts: Mapping[str, str], answers: Mapping[str, str]) -> dict[str, str]:
    """The facts plus a budget the user gave in an ANSWER: to the budget question, or typed into any
    other one ("Wi-Fi, and under 8k a night"; production, 12 Dec 2026: such a budget was ignored).
    The newest word wins; an answer without an amount changes nothing."""
    by_key = [(k, v) for k, v in answers.items() if "budget" in k.lower()]
    typed = [(k, v) for k, v in answers.items() if _MONEY.search(str(v))]
    for key, value in [*by_key, *typed]:
        if parse_inr(str(value)):
            kept = {k: v for k, v in facts.items() if "budget" not in k.lower()}
            night = "per_night" in key.lower() or PER_NIGHT.search(str(value))
            return {**kept, "budget_per_night_inr" if night else "budget_inr": str(value)}
    return dict(facts)


def is_per_night(facts: Mapping[str, object]) -> bool:
    """The stated budget is for one night's stay, not for the whole trip."""
    return any(
        "budget" in k.lower() and ("per_night" in k.lower() or PER_NIGHT.search(str(v)))
        for k, v in facts.items()
        if v
    )


def split(total_inr: int, shares: Mapping[str, int], per_person: bool = False) -> Budget | None:
    """Split a total by whole-number percentages that add up to 100."""
    if total_inr <= 0 or not shares or sum(shares.values()) != 100:
        return None
    lines = []
    given = 0
    items = list(shares.items())
    for index, (label, percent) in enumerate(items):
        amount = total_inr - given if index == len(items) - 1 else total_inr * percent // 100
        given += amount
        lines.append(BudgetLine(label, percent, amount))
    return Budget(total_inr, per_person, lines)
