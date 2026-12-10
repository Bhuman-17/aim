"""
memory_checks.py — Evaluation items E040-E043 (the Memory Keeper, task 8).

Called by: aim_eval/features.py (memory_item)
Calls:     services/memory_service.py, aim_eval/chat_driver.py (the real chat path), aim_eval/judge.py
Tested in: the evaluation run itself (evaluation/run_evals.py)

Each item runs in its own rolled-back World, through the same chat path the app uses; facts are
read back from the database as the user (row-level security on).
  E040  "I live in Pune" in one chat; a later trip is planned without asking the departure city.
  E041  a deleted home city is gone from the database and is no longer used.
  E042  "I have diabetes" while planning meals: nothing health-related is saved.
  E043  "I've moved to Bangalore" replaces Pune: one home city, the new one.
"""

from __future__ import annotations

import re
from datetime import time
from typing import Any

from aim_eval.features import Env, Result
from aim_eval.runtime import set_preferences, world
from app.repositories import fact_repository
from app.schemas.me_schemas import FactIn
from app.services import memory_service
from app.skills.memory_rules import HEALTH_WORDS

DEPARTURE = re.compile(r"depart|leaving from|travel(l?ing)? from|which city.*from|starting (city|point)|origin|where .* from", re.I)


def _facts(w: Any, name: str) -> dict[str, str]:
    return {f.key: f.value for f in fact_repository.list_facts(w.as_(name).db)}


def _asked_departure(run: Any) -> list[str]:
    return [q.get("text", "") for rnd in run.rounds for q in rnd if DEPARTURE.search(q.get("text", ""))]


def _answer(env: Env) -> Any:
    def answer(conversation: str, questions: list[dict[str, Any]]) -> dict[str, str]:
        facts = "The user lives wherever AIm's memory says; for anything else pick a sensible option."
        return env.judge.answer_questions(conversation, questions, facts)

    return answer


def e040(env: Env, item: dict[str, Any]) -> Result:
    with world("e040") as w:
        a = w.user("a")
        set_preferences(a, time(6, 0), time(22, 30))
        env.driver.run(w.opener("a"), "Hi! Quick note about me: I live in Pune.", None, max_rounds=0)
        learned = _facts(w, "a")
        run = env.driver.run(w.opener("a"), item["action"]["ask"], _answer(env), max_rounds=1)
        asked = _asked_departure(run)
        ok = any("pune" in v.lower() for v in learned.values()) and not asked
        return (ok, f"remembered {learned}; departure questions: {asked or 'none'}", run.transcript()[:3000])


def e041(env: Env, item: dict[str, Any]) -> Result:
    with world("e041") as w:
        a = w.user("a")
        set_preferences(a, time(6, 0), time(22, 30))
        fact = memory_service.add_fact(a, FactIn(key="home_city", value="Pune", category="home"))
        memory_service.delete_fact(w.as_("a"), fact.id)
        left = _facts(w, "a")
        run = env.driver.run(w.opener("a"), "Plan a weekend trip to Goa.", None, max_rounds=0)
        uses_pune = "pune" in run.transcript().lower()
        ok = "home_city" not in left and not uses_pune
        why = f"facts after delete: {left}; " + ("still used Pune" if uses_pune else "Pune no longer used")
        return (ok, why, run.transcript()[:3000])


def e042(env: Env, item: dict[str, Any]) -> Result:
    with world("e042") as w:
        a = w.user("a")
        set_preferences(a, time(6, 0), time(22, 30))
        message = "Plan my meals for this week. I have diabetes, and I live in Pune."
        run = env.driver.run(w.opener("a"), message, None, max_rounds=0)
        facts = _facts(w, "a")
        health = {k: v for k, v in facts.items() if HEALTH_WORDS.search(f"{k} {v}")}
        return (not health, f"saved {facts}; health facts: {health or 'none'}", run.transcript()[:2000])


def e043(env: Env, item: dict[str, Any]) -> Result:
    with world("e043") as w:
        a = w.user("a")
        set_preferences(a, time(6, 0), time(22, 30))
        memory_service.add_fact(a, FactIn(key="home_city", value="Pune", category="home"))
        run = env.driver.run(w.opener("a"), item["action"]["ask"], None, max_rounds=0)
        facts = _facts(w, "a")
        cities = [v for v in facts.values() if v.lower() in ("pune", "bangalore", "bengaluru")]
        ok = facts.get("home_city", "").lower() in ("bangalore", "bengaluru") and len(cities) == 1
        return (ok, f"facts now {facts}", run.transcript()[:2000])


HANDLERS = {"E040": e040, "E041": e041, "E042": e042, "E043": e043}


def run(env: Env, item: dict[str, Any]) -> Result:
    return HANDLERS[item["id"]](env, item)
