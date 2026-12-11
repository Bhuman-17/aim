"""
llm.py — The one door to the language model: structured answers and the moderation check.

Called by: every agent in this folder (through AgentDeps.llm), services/chat_service.py (builds it)
Calls:     langchain-openai (ChatOpenAI, structured output), the OpenAI moderation endpoint
Tested in: tests/unit/agents/test_llm_effort.py (effort_for),
           tests/unit/agents/test_graph.py (with tests/fakes/fake_llm.py instead of this class),
           tests/unit/core/test_usage_limit.py (MeteredGateway)

Rules:
  * Agents never import ChatOpenAI themselves; they ask the gateway for a Pydantic object.
    Tests swap in a fake gateway, so the default test run never calls OpenAI.
  * Two tiers: SMART (Safety review, Clarifier, Curriculum, Critic) and FAST (Router, Conversation).
  * MeteredGateway wraps any gateway for one user: each model answer is counted against the daily
    cost guard (core/usage_limit.py) BEFORE it is sent; the free moderation check is not counted.
  * `trace=False` keeps a call out of Langfuse. The Safety Gate always uses it: only the verdict
    category is logged, never the user's text (CLAUDE.md, Safety Gate).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from langchain_core.messages import BaseMessage, SystemMessage
from pydantic import BaseModel

from app.core.usage_limit import Budget

# The first GPT-5 models accepted reasoning_effort="minimal"; from GPT-5.1 on it is "none" (and "minimal"
# is a 400 error). Older .env files say "minimal", so it is translated for the newer models.
_MINIMAL_MODELS = ("gpt-5", "gpt-5-mini", "gpt-5-nano")


def effort_for(model: str, effort: str) -> str:
    """The reasoning effort to send: "minimal" becomes "none" for models that don't accept it."""
    base = model.split("-20")[0]  # "gpt-5-mini-2025-08-07" -> "gpt-5-mini"
    if effort == "minimal" and base not in _MINIMAL_MODELS:
        return "none"
    if effort == "none" and base in _MINIMAL_MODELS:
        return "minimal"
    return effort


class Tier(StrEnum):
    SMART = "smart"
    FAST = "fast"
    CRITIC = "critic"  # its own model (LLM_MODEL_CRITIC), cheapest that passes the evals


@dataclass(frozen=True)
class ModerationResult:
    flagged: bool
    categories: frozenset[str] = field(default_factory=frozenset)  # e.g. {"self-harm/intent"}


class LlmGateway(Protocol):
    def structured[M: BaseModel](
        self, tier: Tier, schema: type[M], system: str, messages: Sequence[BaseMessage], trace: bool = True
    ) -> M: ...

    def moderate(self, text: str) -> ModerationResult: ...


class OpenAIGateway:
    """The real gateway. Built once per request by chat_service with the Langfuse handler (if any)."""

    def __init__(self, settings: Any, callbacks: list[Any] | None = None) -> None:
        from langchain_openai import ChatOpenAI
        from openai import OpenAI

        self._settings = settings
        self._callbacks = callbacks or []
        critic = settings.llm_model_critic or settings.llm_model_smart
        self._models = {
            Tier.SMART: ChatOpenAI(
                model=settings.llm_model_smart,
                api_key=settings.openai_api_key,
                reasoning_effort=effort_for(settings.llm_model_smart, settings.chat_agent_planner_effort),
                timeout=90,
                max_retries=2,
            ),
            Tier.FAST: ChatOpenAI(
                model=settings.llm_model_fast,
                api_key=settings.openai_api_key,
                reasoning_effort=effort_for(settings.llm_model_fast, settings.chat_reasoning_effort),
                timeout=60,
                max_retries=2,
            ),
            Tier.CRITIC: ChatOpenAI(
                model=critic,
                api_key=settings.openai_api_key,
                reasoning_effort=effort_for(critic, settings.llm_critic_effort),
                timeout=60,
                max_retries=2,
            ),
        }
        self._openai = OpenAI(api_key=settings.openai_api_key, timeout=30, max_retries=2)

    def structured[M: BaseModel](
        self, tier: Tier, schema: type[M], system: str, messages: Sequence[BaseMessage], trace: bool = True
    ) -> M:
        runnable = self._models[tier].with_structured_output(schema)
        config = {"callbacks": self._callbacks if trace else [], "run_name": schema.__name__}
        result = runnable.invoke([SystemMessage(system), *messages], config=config)  # type: ignore[arg-type]
        if not isinstance(result, schema):
            raise TypeError(f"Model did not return a {schema.__name__}")
        return result

    def moderate(self, text: str) -> ModerationResult:
        response = self._openai.moderations.create(model="omni-moderation-latest", input=text)
        result = response.results[0]
        flagged_categories = {
            name for name, value in result.categories.model_dump(by_alias=True).items() if value is True
        }
        return ModerationResult(flagged=result.flagged, categories=frozenset(flagged_categories))


class MeteredGateway:
    """One user's gateway with the cost guard in front: raises UsageLimitError instead of calling the
    model once that user (or the whole app) has used today's calls."""

    def __init__(self, inner: LlmGateway, budget: Budget, user_id: uuid.UUID) -> None:
        self._inner = inner
        self._budget = budget
        self._user_id = user_id

    def structured[M: BaseModel](
        self, tier: Tier, schema: type[M], system: str, messages: Sequence[BaseMessage], trace: bool = True
    ) -> M:
        self._budget.charge(self._user_id)
        return self._inner.structured(tier, schema, system, messages, trace)

    def moderate(self, text: str) -> ModerationResult:
        return self._inner.moderate(text)  # free at OpenAI: not counted
