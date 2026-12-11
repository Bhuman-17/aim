"""test_critic_patch.py — The Critic's fix-up pass changes only the failing steps (decision 3,
11 Dec 2026): fix_only picks them, keep_passing_steps puts every other step back word for word."""

from __future__ import annotations

from app.agents.critic_agent import fix_only
from app.agents.curriculum_agent import keep_passing_steps
from app.agents.schemas import CriticOutput

SRC = {"kind": "url", "url": "https://example.org", "title": "Source"}


def _draft(*titles: str, sources: tuple[bool, ...] = ()) -> dict:
    flags = sources or tuple(True for _ in titles)
    return {
        "title": "Plan",
        "steps": [
            {"position": i, "title": t, "source_ref": SRC if has else None}
            for i, (t, has) in enumerate(zip(titles, flags, strict=True), start=1)
        ],
    }


def test_fix_only_the_failing_steps_and_steps_without_a_source() -> None:
    out = CriticOutput(approved=False, unsafe=False, must_revise=True, failing_steps=[2, 9])
    assert fix_only(_draft("a", "b", "c", "d", sources=(True, True, False, True)), out) == [2, 3]


def test_a_whole_plan_problem_may_change_everything() -> None:
    out = CriticOutput(approved=False, unsafe=False, must_revise=True)  # no failing steps named
    assert fix_only(_draft("a", "b", "c"), out) == []
    every = CriticOutput(approved=False, unsafe=False, must_revise=True, failing_steps=[1, 2, 3])
    assert fix_only(_draft("a", "b", "c"), every) == []


def test_steps_that_passed_are_kept_word_for_word() -> None:
    before = _draft("Read syllabus", "Old step 2", "Mock tests")
    after = _draft("Read the syllabus!", "New step 2", "Mock test series")
    merged = keep_passing_steps(after, {"draft": before, "fix": [2]})
    assert [s["title"] for s in merged["steps"]] == ["Read syllabus", "New step 2", "Mock tests"]


def test_a_changed_step_count_keeps_the_new_plan() -> None:
    before = _draft("a", "b")
    after = _draft("a", "b", "c")
    assert keep_passing_steps(after, {"draft": before, "fix": [2]}) == after
    assert keep_passing_steps(after, None) == after
