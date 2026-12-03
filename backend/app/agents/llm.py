"""
llm.py — The one door to the language model: structured answers and the moderation check.

Called by: every agent in this folder (through AgentDeps.llm), services/chat_service.py (builds it)
Calls:     langchain-openai (ChatOpenAI, structured output), the OpenAI moderation endpoint
Tested in: tests/unit/agents/test_graph.py (with tests/fakes/fake_llm.py instead of this class)

Rules:
  * Agents never import ChatOpenAI themselves; they ask the gateway for a Pydantic object.
    Tests swap in a fake gateway, so the default test run never calls OpenAI.
  * Two tiers: SMART (Safety review, Clarifier, Curriculum, Critic) and FAST (Router, Conversation).
  * `trace=False` keeps a call out of Langfuse. The Safety Gate always uses it: only the verdict
    category is logged, never the user's text (CLAUDE.md, Safety Gate).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from langchain_core.messages import BaseMessage, SystemMessage
from pydantic import BaseModel


class Tier(StrEnum):
    SMART = "smart"
    FAST = "fast"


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
        self._models = {
            Tier.SMART: ChatOpenAI(
                model=settings.llm_model_smart,
                api_key=settings.openai_api_key,
                reasoning_effort=settings.chat_agent_planner_effort,
                timeout=90,
                max_retries=2,
            ),
            Tier.FAST: ChatOpenAI(
                model=settings.llm_model_fast,
                api_key=settings.openai_api_key,
                reasoning_effort=settings.chat_reasoning_effort,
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
