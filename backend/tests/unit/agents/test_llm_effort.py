"""
test_llm_effort.py — agents/llm.effort_for: "minimal" (first GPT-5 models) and "none" (GPT-5.1 and later)
are translated, so an old .env never sends a value the model rejects with a 400.

Tests: app/agents/llm.py (effort_for)
"""

import pytest

from app.agents.llm import effort_for


@pytest.mark.parametrize(
    ("model", "effort", "sent"),
    [
        ("gpt-5.4-mini", "minimal", "none"),
        ("gpt-5.4-nano", "minimal", "none"),
        ("gpt-5.4-mini", "low", "low"),
        ("gpt-5.4-mini", "none", "none"),
        ("gpt-5-mini", "minimal", "minimal"),
        ("gpt-5-nano-2025-08-07", "none", "minimal"),
        ("gpt-5-mini", "medium", "medium"),
    ],
)
def test_effort_for(model: str, effort: str, sent: str) -> None:
    assert effort_for(model, effort) == sent
