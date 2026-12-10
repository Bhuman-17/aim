"""skills/spoken_text.py: replies become plain speakable text, never longer than the limit."""

from hypothesis import given
from hypothesis import strategies as st

from app.skills.spoken_text import spoken_text


def test_markdown_links_citations_and_emoji_are_not_read_aloud():
    reply = (
        "## Your plan\n- **Read** the [official syllabus](https://gate.example.org/s) [p. 3]\n"
        "1. Book trains -> IRCTC 🚆 https://www.irctc.co.in/"
    )
    assert spoken_text(reply) == "Your plan Read the official syllabus Book trains to IRCTC"


def test_long_replies_stop_at_a_sentence_end():
    reply = "First sentence here. " * 40
    out = spoken_text(reply, max_chars=100)
    assert len(out) <= 100 and out.endswith(".")


@given(st.text(max_size=3000), st.integers(min_value=20, max_value=800))
def test_never_longer_than_the_limit(text, limit):
    assert len(spoken_text(text, limit)) <= limit + 1  # +1 for the closing ellipsis
