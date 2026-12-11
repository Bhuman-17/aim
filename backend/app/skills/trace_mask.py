"""trace_mask.py — What AIm's quality traces (Langfuse) may keep outside development: no email addresses,
phone numbers or names, and no long stretches of what a person wrote. Numbers, booleans, timings,
scores, labels and the length of every text stay, so traces still explain speed and quality.

Rules (applied to every string, at any depth of dicts / lists / tuples):
1. Emails -> [email]; phone numbers (7+ digits, with +, spaces, dashes or brackets) -> [phone].
2. Names after a cue -> [name]: "my name is / I'm called / call me X", a family or social word
   ("my sister Priya", "friend Rahul", "boss Mr Shah"), or a title ("Mr / Ms / Mrs / Dr X").
   Names with no cue can't be told from ordinary words without a model; the length trim (rule 3)
   bounds what is left.
3. Text longer than MAX_TEXT characters keeps its first KEEP_TEXT characters and a marker with the
   original length: "...[trimmed, 1840 chars]".
Unknown objects (LangChain messages and the like) are traced as their masked text.

Called by: services/chat_service.py (Langfuse(mask=...), production and preview only).
Calls: nothing (pure).  Tested in: tests/unit/skills/test_trace_mask.py.
"""

from __future__ import annotations

import re
from typing import Any

MAX_TEXT = 300
KEEP_TEXT = 200

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
PHONE = re.compile(r"(?<![\w.])\+?\(?\d[\d\s().-]{5,}\d(?![\w.])")
_RELATION = (
    r"sister|brother|sis|bro|wife|husband|partner|girlfriend|boyfriend|fianc[eé]e?|friend|mom|mum|mother|"
    r"dad|father|son|daughter|cousin|aunt|uncle|grandma|grandpa|grandmother|grandfather|niece|nephew|"
    r"boss|manager|colleague|teacher|coach|neighbou?r|roommate|landlord|client|bhai|didi|bhabhi"
)
NAME_AFTER_CUE = re.compile(
    r"(?P<cue>(?i:\b(?:my name is|name's|i am called|i'm called|call me|this is|"
    rf"(?:my|our|his|her|their)\s+(?:\w+\s+)?(?:{_RELATION})|(?:{_RELATION})|"
    r"mr|mrs|ms|miss|dr|prof))\.?,?\s+)"
    r"(?P<name>[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,2})"  # only the cue ignores case: a name is capitalised
)


def _phone(match: re.Match[str]) -> str:
    return "[phone]" if sum(c.isdigit() for c in match.group(0)) >= 7 else match.group(0)


def mask_text(text: str) -> str:
    masked = EMAIL.sub("[email]", text)
    masked = PHONE.sub(
        lambda m: "[phone]" if sum(c.isdigit() for c in m.group(0)) >= 7 else m.group(0), masked
    )
    masked = NAME_AFTER_CUE.sub(lambda m: m.group("cue") + "[name]", masked)
    if len(masked) > MAX_TEXT:
        masked = f"{masked[:KEEP_TEXT]}...[trimmed, {len(text)} chars]"
    return masked


def mask_for_tracing(data: Any = None, **kwargs: Any) -> Any:
    """Langfuse's mask hook (called as mask(data=...)): the same shape, with text made safe."""
    if "data" in kwargs:
        data = kwargs["data"]
    if data is None or isinstance(data, bool | int | float):
        return data
    if isinstance(data, str):
        return mask_text(data)
    if isinstance(data, dict):
        return {key: mask_for_tracing(value) for key, value in data.items()}
    if isinstance(data, list | tuple | set):
        return [mask_for_tracing(value) for value in data]
    content = getattr(data, "content", None)
    if isinstance(content, str | list):  # a LangChain message
        return {"type": getattr(data, "type", type(data).__name__), "content": mask_for_tracing(content)}
    return mask_text(str(data))
