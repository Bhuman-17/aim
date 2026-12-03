"""The backend's disclaimer texts must match docs/DISCLAIMERS.md word for word."""

import re
from pathlib import Path

from app.core import disclaimers

DOC = Path(__file__).resolve().parents[4] / "docs" / "DISCLAIMERS.md"


def normalise(text: str) -> str:
    text = re.sub(r"\*\*|^\s*-\s+\w+:\*\*|^\s*-\s+", "", text, flags=re.MULTILINE)
    return " ".join(text.split())


def test_every_text_appears_in_the_doc():
    doc = normalise(DOC.read_text(encoding="utf-8"))
    texts = [
        disclaimers.PLAN_PREVIEW_LINE,
        disclaimers.REFUSAL,
        disclaimers.SUPPORT,
        *disclaimers.CARE_NOTES.values(),
    ]
    for text in texts:
        assert normalise(text) in doc, text


def test_care_notes_cover_every_care_area():
    from app.agents.schemas import CareArea

    assert set(disclaimers.CARE_NOTES) == {area.value for area in CareArea}
