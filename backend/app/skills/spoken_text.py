"""
spoken_text.py — A chat reply turned into words to speak: no Markdown, links, citations or emoji, and
cut at a sentence end within the limit. Deterministic: it removes things, it never adds words.

Called by: services/voice_service.py
Calls:     nothing (pure)
Tested in: tests/unit/skills/test_spoken_text.py

Ported from FinDoc's spoken_text (read-only copy), adapted to AIm's replies ([p. N] note citations).
"""

from __future__ import annotations

import re

MAX_SPOKEN_CHARS = 600


def spoken_text(text: str, max_chars: int = MAX_SPOKEN_CHARS) -> str:
    value = str(text or "")
    value = re.sub(r"```.*?```", " ", value, flags=re.S)
    value = re.sub(r"\[([^\]]+)\]\((?:https?://)[^)]+\)", r"\1", value)  # [label](url) -> label
    value = re.sub(r"https?://\S+", "", value)
    value = re.sub(r"\[p\.\s*\d+\]", "", value)  # note citations
    value = re.sub(r"^#{1,6}\s*", "", value, flags=re.M)
    value = value.replace("**", "").replace("__", "").replace("`", "")
    value = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", value, flags=re.M)
    value = re.sub(r"[\U0001F300-\U0001FAFF☀-➿]", "", value)
    value = value.replace("->", " to ").replace("→", " to ")
    value = re.sub(r"\s+", " ", value).strip()
    if len(value) <= max_chars:
        return value
    cut = value[:max_chars]
    last = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    if last > max_chars * 0.5:
        return cut[: last + 1]
    return cut[: cut.rfind(" ")].rstrip(",;:") + "…"
