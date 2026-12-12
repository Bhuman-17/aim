"""
test_voice.py — AIm's voice block (prompts/voice_prompt.md) stays in step with docs/VOICE.md, uses the
first name only when known, and reaches the prompts that write words the user reads.

Tests: app/agents/common.py (voice), app/agents/prompts/voice_prompt.md
"""

import re
from datetime import date
from pathlib import Path

from app.agents.common import AgentDeps, load_prompt, voice
from tests.fakes.fake_llm import FakeLlm, FakeSearch

DOC = Path(__file__).resolve().parents[4] / "docs" / "VOICE.md"


def _deps(name: str = "") -> AgentDeps:
    return AgentDeps(llm=FakeLlm({}), search=FakeSearch(), today=date(2026, 12, 12), first_name=name)


def test_every_example_in_the_prompt_is_in_docs_voice() -> None:
    doc = DOC.read_text(encoding="utf-8")
    examples = re.findall(r'^(?:Good|Bad): "(.+)"$', load_prompt("voice"), re.M)
    assert len(examples) >= 4
    for example in examples:
        assert example in doc, example


def test_the_first_name_only_when_known() -> None:
    assert "their first name is Priya" in voice(_deps("Priya"))
    unnamed = voice(_deps())
    assert "never guess or invent one" in unnamed and "{name_hint}" not in unnamed
    assert "At most one emoji" in unnamed and "Mirror the user's language" in unnamed
