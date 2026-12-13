"""
clarifier_agent.py — Asks the few follow-up questions a good plan needs (max 2 rounds).

Called by: agents/graph.py (node "clarifier"; node "ask_questions" pauses for the answers)
Calls:     agents/llm.py (SMART, structured ClarifierOutput), skills/plan_inputs.py (fixed questions)
Tested in: tests/unit/agents/test_graph.py

First the model EXTRACTS what the user already said (dates, places, budget, people, hours; Hinglish
too) into PilotState.extracted, and copies the values the fixed questions need; skills/stated_answers.py
checks them (a past date becomes a question, an impossible value is ignored) and fills the answers,
so nothing already said is asked again ("in 30 days" becomes the deadline in the skill). A model
question whose fact_key (or id) is already known is dropped (skills/question_filter.py). Each round
asks at most question_cap() questions (the playbook's max, 2 once 4+ details were given; never > 3):
  * a contradiction in what the user said, and a date that has passed, first;
  * the FIXED questions still missing (deadline, level, sessions per week...), from
    skills/plan_inputs.py, because dates and numbers must never come from the model;
  * plus the model's own context questions (multi_select where several answers apply), in the space left.
After MAX_CLARIFY_ROUNDS, or when the model says it is ready, only missing fixed questions are asked.
Round 1 also shows "I assumed..." chips (skills/assumptions.py: saved memory and playbook defaults),
each editable. The model's up-to-4 optional `extras` are offered once after round 1 was answered
("Answer 4 more" / "Skip"); anything known by then is dropped.
The questions are shown by pausing the graph (LangGraph interrupt) in ask_questions(), a separate
node, so resuming never calls the model a second time.
"""

from __future__ import annotations

import re
from dataclasses import asdict
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from app.agents.common import (
    MAX_CLARIFY_ROUNDS,
    MAX_QUESTIONS_PER_ROUND,
    answers_text,
    conversation,
    deps_from,
    load_prompt,
    user_text,
)
from app.agents.llm import Tier
from app.agents.playbook_library import chosen, fixed_defaults, focus_text, question_caps, skipped_fixed
from app.agents.schemas import ClarifierOutput
from app.agents.state import PilotState
from app.skills import assumptions
from app.skills.memory_rules import DEPARTURE_QUESTION, ORIGIN_KEYS, already_known, remembered_facts
from app.skills.plan_inputs import QuestionKind, Shape, required_questions
from app.skills.question_filter import asks_known, question_cap
from app.skills.stated_answers import date_conflict, prefill
from app.skills.stay_rules import BUDGET_ID, BUDGET_QUESTION, is_stay
from app.skills.typed_answers import DATE_IDS, UNREADABLE_DATE, settle, weekend_plan


def clarify(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    rounds = state.get("clarify_rounds", 0)
    answers = dict(state.get("answers", {}))
    playbooks = chosen(state.get("playbooks"))
    update: dict[str, Any] = {}
    first: list[dict[str, Any]] = []  # contradictions and past dates: always asked first
    model_questions: list[dict[str, Any]] = []
    shape = Shape(state.get("plan_shape") or (playbooks[0].default_shape if playbooks else Shape.EFFORT))

    # The model asks its context questions in round 1; it looks again in round 2 only when round 1
    # had to sort out a contradiction or a past date (each model round costs seconds of waiting).
    model_round = rounds == 0 or (rounds < MAX_CLARIFY_ROUNDS and state.get("model_round_needed"))
    if model_round and not state.get("clarifier_ready"):
        system = load_prompt("clarifier").format(
            max_questions=MAX_QUESTIONS_PER_ROUND,
            preferences=deps.preferences_note,
            profile=deps.profile_note or "nothing saved yet",
            focus=focus_text(playbooks),
            today=deps.today.isoformat(),
            weekday=f"{deps.today:%A}",
            round=rounds + 1,
            max_rounds=MAX_CLARIFY_ROUNDS,
        )
        out = deps.llm.structured(Tier.SMART, ClarifierOutput, system, conversation(state))
        shape = Shape(out.plan_shape)
        the_weekend = weekend_plan(user_text(state, last=1), deps.today, deps.evening)
        if the_weekend:  # the model called it a routine and spread it over a week (DEV, 12 Dec 2026)
            shape = Shape.ITINERARY
        said = {f.key.strip()[:40]: f.value.strip()[:200] for f in out.extracted if f.key.strip()}
        extracted = {**state.get("extracted", {}), **said}
        extracted = {**remembered_facts(deps.memory, extracted), **extracted}  # what the user just said wins
        filled = prefill(
            shape,
            out.stated.model_dump(),
            deps.today,
            skipped_fixed(playbooks),
            extracted,
            fixed_defaults(playbooks),
            [str(m.content) for m in state.get("messages", []) if isinstance(m, HumanMessage)],
            evening=deps.evening,
        )
        for key, value in filled.answers.items():  # never overwrite what the user answered
            answers.setdefault(key, value)
        stated = out.stated.model_dump()
        defaults_used = {
            k: v
            for k, v in fixed_defaults(playbooks).items()
            if not the_weekend and answers.get(k) == v and stated.get(k) in (None, "")
        }
        defaults_used.update({k: v for k, v in filled.assumed.items() if answers.get(k) == v})
        first = [question_dict(q) for q in filled.questions]
        if out.conflict is not None and len(out.conflict.options) >= 2:
            options = tap_options(out.conflict.options)
            as_date = date_conflict(shape, out.conflict.text, options, deps.today)
            if as_date is not None:  # "30 Feb isn't real: 28 Feb or 1 Mar?" IS the date question (G054)
                first = [q for q in first if q["id"] != as_date.id]
                first.insert(0, question_dict(as_date))
            else:
                first.insert(0, _model_question(out.conflict, rounds, "conflict"))
        update.update(
            goal_title=out.goal_title.strip(),
            domain=out.domain.strip(),
            weekend_only=bool(the_weekend),
            plan_shape=shape.value,
            clarifier_ready=out.ready and not first,
            model_round_needed=bool(first),
            clarify_rounds=rounds + 1,
            extracted=extracted,
            answers=answers,
            assumed=assumptions.build(deps.memory, said, defaults_used),
            extra_questions=[
                _model_question(q, rounds, f"x_{q.id}")
                for q in out.extras[:4]
                if len(tap_options(q.options)) >= 2 and not asks_known(q.fact_key, q.id, extracted, answers)
            ],
        )
        if not out.ready:
            model_questions = [
                _model_question(q, rounds)
                for q in out.questions
                if len(tap_options(q.options)) >= 2
                and not already_known(q.text, extracted)
                and not asks_known(q.fact_key, q.id, extracted, answers)
            ]
        if needs_origin(playbooks, extracted, answers):  # the flight/train links need it (G001)
            model_questions = [ORIGIN_QUESTION] + [
                q for q in model_questions if not DEPARTURE_QUESTION.search(q["text"])
            ]
        if needs_stay_budget(state, extracted, answers):  # "book a hotel": always how much a night
            model_questions = [BUDGET_QUESTION] + [
                q for q in model_questions if "budget" not in f"{q['id']} {q['text']}".lower()
            ]

    first_ids = {q["id"] for q in first}
    fixed = [
        question_dict(q) for q in required_questions(shape, deps.today, set(answers)) if q.id not in first_ids
    ]
    asked = [*first, *fixed]
    facts = state.get("extracted", {}) | update.get("extracted", {})
    cap = min(MAX_QUESTIONS_PER_ROUND, question_cap(question_caps(playbooks), len(facts)))
    room = max(0, cap - len(asked))
    pending = (asked + model_questions[:room])[:cap]
    if not pending and not model_round:
        pending = _extras_to_offer(state, facts, answers)
        if pending:
            update.update(extras_offered=True, pending_optional=True)
    update["pending_questions"] = pending
    return update


def _extras_to_offer(
    state: PilotState, facts: dict[str, str], answers: dict[str, str]
) -> list[dict[str, Any]]:
    """After round 1 was answered: the optional extras, once, minus anything known by now."""
    if state.get("extras_offered") or not state.get("questions_asked"):
        return []
    keys = ((q, q["id"].split("_", 2)[-1]) for q in state.get("extra_questions", []))
    return [q for q, key in keys if not asks_known(key, key, facts, answers)]


# The app adds its own "Other" box to every model question; the model's copy would show twice (E14 bug 2).
_OTHER = re.compile(r"^(other|others|something else|anything else)\b.*$", re.IGNORECASE)


def tap_options(options: list[str]) -> list[str]:
    """The model's options without blanks, repeats, or its own "Other" (the app adds that one)."""
    seen: set[str] = set()
    kept: list[str] = []
    for option in options:
        text = option.strip()
        if text and not _OTHER.match(text) and text.lower() not in seen:
            seen.add(text.lower())
            kept.append(text)
    return kept


def _model_question(q: Any, rounds: int, prefix: str = "") -> dict[str, Any]:
    qid = f"q{rounds + 1}_{prefix or q.id}"[:40]
    return {
        "id": qid,
        "text": q.text.strip(),
        "kind": QuestionKind.CHOICE.value,
        "options": [{"label": o, "value": o} for o in tap_options(q.options)[:4]],
        "allow_free_text": True,
        "multi_select": bool(getattr(q, "multi_select", False)),
    }


# India's four busiest airports by passengers: a neutral default list, so the question never offers back a
# home city the user may have just deleted from their memory.
ORIGIN_CITIES = ("Delhi", "Mumbai", "Bengaluru", "Hyderabad")
ORIGIN_QUESTION: dict[str, Any] = {
    "id": "origin",
    "text": "Where will you start from?",
    "kind": QuestionKind.CHOICE.value,
    "options": [{"label": c, "value": c} for c in ORIGIN_CITIES],
    "allow_free_text": True,
    "multi_select": False,
}


def needs_origin(playbooks: list[Any], extracted: dict[str, str], answers: dict[str, str]) -> bool:
    """A trip with a destination and no starting city yet (said, answered or saved as home city)."""
    if not any(p.name == "travel" for p in playbooks) or not extracted.get("destination"):
        return False
    return not any(extracted.get(k) or answers.get(k) for k in ORIGIN_KEYS)


def needs_stay_budget(state: PilotState, extracted: dict[str, str], answers: dict[str, str]) -> bool:
    """A hotel goal without any budget yet (said, or answered earlier)."""
    said = [str(m.content) for m in state.get("messages", []) if isinstance(m, HumanMessage)]
    known = any("budget" in k.lower() and v for k, v in {**extracted, **answers}.items())
    return is_stay(said[-1:], state.get("playbooks") or []) and not known and BUDGET_ID not in answers


def ask_questions(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    """Pause until the user answers. Typed answers to the fixed questions ("In 1 month", "2 din") are read
    by skills/typed_answers.py; only a date that can't be read is asked again, with a clearer question.
    Resumed with {"answers": {question_id: value}}; an edited
    "I assumed..." chip comes back as "assumed_<key>". The optional extras may be skipped (no answers)."""
    pending = state.get("pending_questions", [])
    optional = bool(state.get("pending_optional"))
    chips = [] if optional or state.get("questions_asked") else state.get("assumed", [])
    reply = interrupt(
        {
            "type": "questions",
            "questions": pending,
            "round": state.get("clarify_rounds", 0),
            "assumed": chips,
            "optional": optional,
        }
    )
    given = (reply or {}).get("answers", {}) if isinstance(reply, dict) else {}
    ids = {q["id"] for q in pending}
    new_answers = {k: str(v).strip()[:300] for k, v in given.items() if k in ids and str(v).strip()}
    tapped = all(is_tap(q, new_answers[q["id"]]) for q in pending if q["id"] in new_answers)
    today = deps_from(config).today
    changed = assumptions.edits(given, chips)
    fixed = {**new_answers, **{k: v for k, v in changed.items() if k in assumptions.FIXED_ANSWER_KEYS}}
    settled = {k: settle(k, v, today) for k, v in fixed.items()}
    answers = {**state.get("answers", {}), **{k: v for k, v in settled.items() if v is not None}}
    again = [{**q, "text": UNREADABLE_DATE} for q in pending if q["id"] in DATE_IDS and _unread(q, settled)]
    labels = {c["key"]: c["label"] for c in chips}
    lines = [answers_text(pending, new_answers), *(f"{labels[k]}: {v} (changed)" for k, v in changed.items())]
    summary = "\n".join(line for line in lines if line)
    if not summary:
        summary = "No extras, thanks: plan with what you have." if optional else "(no answers)"
    return {
        "answers": answers,
        "extracted": {**state.get("extracted", {}), **changed},
        "pending_questions": again,
        "pending_optional": False,
        "questions_asked": [*state.get("questions_asked", []), *pending],
        "free_text_answers": not tapped or bool(changed),
        "messages": [HumanMessage(f"My answers:\n{summary}")],
    }


def _unread(question: dict[str, Any], settled: dict[str, str | None]) -> bool:
    return question["id"] in settled and settled[question["id"]] is None


ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_tap(question: dict[str, Any], value: str) -> bool:
    """The answer is one (or, multi-select, several) of the options AIm offered, or a picked date."""
    offered = {str(o.get("value", "")).strip().lower() for o in question.get("options") or []}
    if question.get("kind") == QuestionKind.DATE.value and ISO_DAY.match(value):
        return True
    parts = [p.strip().lower() for p in value.split(",")] if question.get("multi_select") else [value.lower()]
    return bool(parts) and all(p in offered for p in parts)


def question_dict(question: Any) -> dict[str, Any]:
    data = asdict(question)
    data["kind"] = question.kind.value
    # plain strings only: checkpoints must not hold enums (e.g. SkillLevel) the serializer can't name
    data["options"] = [{**o, "value": str(o["value"])} for o in data.get("options") or []]
    return data
