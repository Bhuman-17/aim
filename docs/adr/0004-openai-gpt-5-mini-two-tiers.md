# 0004 — OpenAI gpt-5-mini, configured as two tiers

**Status:** accepted (Day 1)

## Decision
All agents use OpenAI `gpt-5-mini` through `langchain-openai`; embeddings use
`text-embedding-3-small` (1536 dims). Config has two settings, `LLM_MODEL_SMART` (Clarifier,
Curriculum, Critic) and `LLM_MODEL_FAST` (Router, Conversation, chart wording), both set to
`gpt-5-mini` for now.

## Why
The user already knows gpt-5-mini from FinDoc and it is inexpensive. Keeping two settings means
the planning agents can be upgraded to a stronger model with a one-line `.env` change if plan
quality needs it, without slowing down every chat message.
