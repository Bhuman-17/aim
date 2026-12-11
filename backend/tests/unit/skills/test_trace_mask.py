"""test_trace_mask.py — Production traces keep no emails, phone numbers, cued names or long user text,
and keep numbers, labels and the shape of the data (decision 2, 11 Dec 2026)."""

from __future__ import annotations

from langchain_core.messages import HumanMessage

from app.skills.trace_mask import KEEP_TEXT, MAX_TEXT, mask_for_tracing, mask_text


def test_emails_and_phone_numbers_are_removed() -> None:
    out = mask_text("Mail me at asha.k+aim@gmail.com or call +91 98765 43210 / (022) 2345-6789")
    assert "gmail" not in out and "98765" not in out and "2345" not in out
    assert out.count("[email]") == 1 and out.count("[phone]") == 2


def test_numbers_that_are_not_phones_stay() -> None:
    assert mask_text("Run 5 km in 8 weeks, 3 times a week, budget 150000, GATE 2027") == (
        "Run 5 km in 8 weeks, 3 times a week, budget 150000, GATE 2027"
    )


def test_names_after_a_cue_are_removed() -> None:
    cases = {
        "Plan my sister Priya's wedding on 14 Feb": "Plan my sister [name] wedding on 14 Feb",
        "My name is Asha Kulkarni and I want to run": "My name is [name] and I want to run",
        "meeting with Dr. Mehta next week": "meeting with Dr. [name] next week",
        "my best friend Rahul is coming": "my best friend [name] is coming",
    }
    for text, expected in cases.items():
        assert mask_text(text) == expected, text


def test_ordinary_words_after_a_cue_stay() -> None:
    assert (
        mask_text("my sister is getting married, call me later")
        == "my sister is getting married, call me later"
    )


def test_long_text_is_trimmed_with_its_length() -> None:
    text = "a" * (MAX_TEXT + 500)
    out = mask_text(text)
    assert out.startswith("a" * KEEP_TEXT) and out.endswith(f"...[trimmed, {len(text)} chars]")
    assert len(out) < MAX_TEXT


def test_structure_numbers_and_messages() -> None:
    data = {
        "messages": [HumanMessage(content="I'm called Neha, mail neha@x.in")],
        "score": 0.83,
        "ok": True,
        "minutes": [30, 45],
        "label": "fitness",
    }
    out = mask_for_tracing(data=data)
    assert (
        out["score"] == 0.83
        and out["ok"] is True
        and out["minutes"] == [30, 45]
        and out["label"] == "fitness"
    )
    assert out["messages"][0] == {"type": "human", "content": "I'm called [name], mail [email]"}
    assert mask_for_tracing(data=None) is None


def test_masking_is_off_only_in_development() -> None:
    from app.services.chat_service import langfuse_mask

    assert langfuse_mask("development") is None
    assert langfuse_mask("production") is mask_for_tracing
    assert langfuse_mask("preview") is mask_for_tracing
