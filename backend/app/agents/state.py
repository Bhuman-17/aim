"""
state.py — PilotState: everything the planning conversation remembers between turns.

Called by: agents/graph.py and every node in it
Calls:     langgraph (the add_messages reducer)
Tested in: tests/unit/agents/test_graph.py

Saved after every step by the Postgres checkpointer (tables from migration 0002, private per user),
so a conversation can pause for the user's answers or approval and continue later.
Everything stored here is plain JSON-friendly data (dicts, lists, strings).
"""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class PlanStep(TypedDict):
    position: int
    title: str
    description: str
    size: str
    lead_time: str
    prereq_positions: list[int]
    optional: bool
    est_minutes: int  # from skills/effort_estimator.py, never from the model
    source_ref: dict[str, Any] | None  # {"kind": "url", "url", "title"} | {"kind": "document",
    #                                    "document_id", "title", "page"} | None


class PlanDraft(TypedDict):
    title: str
    domain: str
    plan_shape: str
    summary: str
    steps: list[PlanStep]


class PilotState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    document_ids: list[str]  # notes (PDFs) attached to this conversation
    ask_files: bool  # asked from the Library's "Ask your files" box: answer from the files
    library_files: list[str]  # the titles of the user's uploaded files (set by the router)
    file_question: str  # notes_progress: the part the files answer (split by the router)
    progress_question: str  # notes_progress: the part about the user's own progress
    notes_missed: bool  # a chat question tried on the files found nothing: the normal chat answers
    # Safety Gate
    verdict: str  # allow | allow_with_care | clarify | refuse | support
    refuse_category: str  # with refuse: which rule (schemas.RefuseCategory), for the reviewers' queue
    care_area: str | None
    safety_clarifications: int  # how many times the gate asked "what do you mean?"
    # Router (the Orchestrator)
    intent: str
    playbooks: list[str]  # e.g. ["travel"], ["exam", "fitness"], ["clarify"] (agents/playbooks/)
    # Clarifier
    phase: str  # clarify | missing | revise | approval | done
    goal_title: str
    domain: str
    plan_shape: str
    weekend_only: bool  # "plan my weekend": exactly Saturday and Sunday, day by day
    clarify_rounds: int
    clarifier_ready: bool
    pending_questions: list[dict[str, Any]]
    questions_asked: list[dict[str, Any]]  # every question shown, to save in goal_answers
    free_text_answers: bool  # the last answers include typed text (not only taps): re-judge them
    model_round_needed: bool  # round 1 asked about a contradiction / past date: the model looks again
    answers: dict[str, str]
    extracted: dict[str, str]  # facts the user already gave (destination, start_date, budget_inr, ...)
    assumed: list[
        dict[str, Any]
    ]  # "I assumed..." chips: memory facts and playbook defaults (skills/assumptions.py)
    extra_questions: list[
        dict[str, Any]
    ]  # up to 4 optional questions, offered after round 1 ("Answer 4 more")
    extras_offered: bool
    pending_optional: bool  # the pending questions are the optional extras (the user may skip them)
    # Research + Curriculum + Critic
    sources: list[dict[str, Any]]  # web results ("kind": "url") and note passages ("kind": "document")
    hotels: list[str]  # real hotel names found in the search results (skills/stay_rules.py)
    draft: PlanDraft | None
    revision_note: str
    replan_kind: str  # intent replan: clear_today | missed
    plan_change: dict[str, Any] | None  # the change the replan node proposed or applied
    revision_reasons: list[str]  # why the Critic asked for each revision (evals and traces; not shown)
    revisions: int
    # The Critic's fix-up pass changes only these steps; the rest of this draft is kept word for word.
    revision_keep: dict[str, Any] | None
    early_preview: bool  # the plan passed the quick screen and is shown while the Critic checks it
    critic_flags: list[str]
    unsafe_steps: list[str]  # the text of the steps the Critic called unsafe before the rewrite
    hide_preview: bool  # an unsafe step was found: take the early preview off the screen
    # Approval
    goal_id: str | None
