"""
fact_display.py — How a fact AIm picked up from the user's words is shown on its chip ("Here's what I
picked up"): "bangalore" -> "Bangalore", "luxury, wi-fi" -> "Luxury, Wi-Fi", "2026-12-23" -> "Wed 23 Dec
2026". Text the user already capitalised is left exactly as typed.

Called by: services/chat_service.py (picked_up)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_fact_display.py
"""

from __future__ import annotations

import re
from datetime import date

# words always written one way (short forms and brand-like spellings)
FIXED_WORDS = {
    "wifi": "Wi-Fi",
    "wi-fi": "Wi-Fi",
    "ac": "AC",
    "tv": "TV",
    "aws": "AWS",
    "upsc": "UPSC",
    "gate": "GATE",
    "neet": "NEET",
    "jee": "JEE",
    "ielts": "IELTS",
    "gre": "GRE",
    "gmat": "GMAT",
    "ca": "CA",
    "uk": "UK",
    "usa": "USA",
    "uae": "UAE",
    "ui": "UI",
    "ux": "UX",
}
_WORD = re.compile(r"[A-Za-z][A-Za-z-]*")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def proper_value(value: object) -> str:
    text = str(value).strip()
    if not text:
        return ""
    if _ISO.match(text):
        try:
            day = date.fromisoformat(text)
            return f"{day:%a} {day.day} {day:%b %Y}"
        except ValueError:
            return text
    if text != text.lower():  # the user's own capitals win
        return text
    text = _WORD.sub(lambda m: FIXED_WORDS.get(m.group(0), m.group(0)), text)
    # each item of a list starts with a capital: "luxury, wi-fi, breakfast" -> "Luxury, Wi-Fi, Breakfast"
    return ", ".join(part[:1].upper() + part[1:] for part in text.split(", "))
