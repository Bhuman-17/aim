"""
display_name.py — Which name AIm may call a person: never an email address, nor the part before "@"
(that is how a "+tag" like "jane+aim" ended up as someone's name on the live site).

pick_name(name, given_name, nickname) returns the first token claim that is a real name, or None, in
which case the app asks once: "What should AIm call you?". clean_name() is the check for what a user
types in that box and for names already saved.

Called by: core/security.py (token claims), services/me_service.py (saved names, the name box),
           services/team_service.py (teammates' names)
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_display_name.py
"""

from __future__ import annotations

import re

MAX_NAME = 60
# Anything that looks like an address or a handle with a "+tag": a@b, a@b.c, a+tag, "mailto:".
_EMAIL_LIKE = re.compile(r"@|\+\w|^mailto:", re.IGNORECASE)
_SPACES = re.compile(r"\s+")


def clean_name(value: object) -> str | None:
    """The name tidied (spaces collapsed, trimmed), or None when it isn't usable as a name."""
    if not isinstance(value, str):
        return None
    name = _SPACES.sub(" ", value).strip()
    if not name or len(name) > MAX_NAME or _EMAIL_LIKE.search(name):
        return None
    if not any(ch.isalpha() for ch in name):  # "123", "---"
        return None
    return name


def pick_name(*candidates: object) -> str | None:
    """The first usable name, in the order given (name, given_name, nickname)."""
    for candidate in candidates:
        name = clean_name(candidate)
        if name:
            return name
    return None


def teammate_name(display_name: str | None) -> str:
    """What teammates see: the saved name, or "Teammate" (never the email or a part of it)."""
    return clean_name(display_name) or "Teammate"
